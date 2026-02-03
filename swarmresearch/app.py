"""
SwarmResearch - Autonomous Research Agent
Runs on rails (heavy compute)
Searches, fetches, analyzes, and synthesizes research

Features:
- Web search (DuckDuckGo)
- arXiv search
- GitHub repo unpacking
- URL content extraction
- Research synthesis via heph7b
"""
import asyncio
import hashlib
import httpx
import logging
import json
import os
import re
import base64
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from urllib.parse import urlparse, quote
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
NAS_URL = os.getenv("NAS_URL", "http://100.84.30.79:8402")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://100.69.222.16:8420")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
HEPH_MODEL = os.getenv("HEPH_MODEL", "hephaestus:7b")
NODE_ID = os.getenv("NODE_ID", "swarmresearch")
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "swarm-internal-2024")

app = FastAPI(
    title="SwarmResearch",
    description="Autonomous Research Agent for Swarm Protocol",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============ Request/Response Models ============

class ResearchRequest(BaseModel):
    query: str
    depth: str = "medium"  # quick, medium, deep
    sources: List[str] = Field(default_factory=lambda: ["web", "arxiv"])
    max_results: int = 10
    synthesize: bool = True


class ResearchResult(BaseModel):
    query: str
    sources_searched: List[str]
    results_found: int
    findings: List[Dict[str, Any]]
    synthesis: Optional[str] = None
    key_claims: List[str] = Field(default_factory=list)
    research_id: str
    timestamp: str
    stored: bool


class GitHubUnpackRequest(BaseModel):
    repo_url: str  # e.g., https://github.com/owner/repo
    branch: str = "main"
    include_code: bool = True
    max_files: int = 50


class GitHubUnpackResponse(BaseModel):
    repo: str
    description: str
    language: str
    stars: int
    files_analyzed: int
    readme: str
    structure: List[str]
    key_files: List[Dict[str, str]]
    research_id: str


class SearchRequest(BaseModel):
    query: str
    source: str = "web"  # web, arxiv, github, pubmed
    max_results: int = 10


# ============ Search Functions ============

async def search_duckduckgo(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Search DuckDuckGo for web results"""
    try:
        # Use DuckDuckGo HTML search (no API key needed)
        url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                logger.warning(f"DuckDuckGo returned {response.status_code}")
                return []

            html = response.text
            results = []

            # Parse results using multiple patterns
            # Pattern 1: result__a links
            links = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', html)
            snippets = re.findall(r'class="result__snippet"[^>]*>([^<]+)</a>', html)

            for i, (link_url, title) in enumerate(links[:max_results]):
                snippet = snippets[i] if i < len(snippets) else ""
                # Decode DuckDuckGo redirect URL
                if 'uddg=' in link_url:
                    match = re.search(r'uddg=([^&]+)', link_url)
                    if match:
                        from urllib.parse import unquote
                        link_url = unquote(match.group(1))

                results.append({
                    "title": title.strip(),
                    "url": link_url,
                    "snippet": snippet.strip(),
                    "source": "duckduckgo"
                })

            logger.info(f"DuckDuckGo found {len(results)} results for: {query}")
            return results

    except Exception as e:
        logger.error(f"DuckDuckGo search error: {e}")
        return []


async def search_arxiv(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Search arXiv for papers"""
    try:
        url = f"https://export.arxiv.org/api/query?search_query=all:{quote(query)}&start=0&max_results={max_results}"

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url)

            if response.status_code != 200:
                return []

            # Parse Atom XML
            xml = response.text
            results = []

            # Extract entries
            entries = re.findall(r'<entry>(.*?)</entry>', xml, re.DOTALL)

            for entry in entries[:max_results]:
                title = re.search(r'<title>([^<]+)</title>', entry)
                summary = re.search(r'<summary>([^<]+)</summary>', entry)
                arxiv_id = re.search(r'<id>([^<]+)</id>', entry)
                published = re.search(r'<published>([^<]+)</published>', entry)

                if title and summary:
                    results.append({
                        "title": title.group(1).strip().replace('\n', ' '),
                        "url": arxiv_id.group(1) if arxiv_id else "",
                        "snippet": summary.group(1).strip()[:500].replace('\n', ' '),
                        "published": published.group(1) if published else "",
                        "source": "arxiv"
                    })

            return results

    except Exception as e:
        logger.error(f"arXiv search error: {e}")
        return []


async def search_github(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Search GitHub for repositories"""
    try:
        url = f"https://api.github.com/search/repositories?q={quote(query)}&sort=stars&per_page={max_results}"
        headers = {"Accept": "application/vnd.github.v3+json"}

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                return []

            data = response.json()
            results = []

            for repo in data.get("items", [])[:max_results]:
                results.append({
                    "title": repo["full_name"],
                    "url": repo["html_url"],
                    "snippet": repo.get("description", "")[:300] or "No description",
                    "stars": repo["stargazers_count"],
                    "language": repo.get("language", "Unknown"),
                    "source": "github"
                })

            return results

    except Exception as e:
        logger.error(f"GitHub search error: {e}")
        return []


# ============ GitHub Unpacking ============

async def unpack_github_repo(repo_url: str, branch: str = "main", max_files: int = 50) -> Dict[str, Any]:
    """Unpack a GitHub repository - get README, structure, key files"""
    try:
        # Parse repo URL
        parsed = urlparse(repo_url)
        path_parts = parsed.path.strip('/').split('/')

        if len(path_parts) < 2:
            return {"error": "Invalid GitHub URL"}

        owner, repo = path_parts[0], path_parts[1]
        api_base = f"https://api.github.com/repos/{owner}/{repo}"

        headers = {"Accept": "application/vnd.github.v3+json"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            # Get repo info
            repo_response = await client.get(api_base, headers=headers)
            if repo_response.status_code != 200:
                return {"error": f"Could not fetch repo: {repo_response.status_code}"}

            repo_data = repo_response.json()

            # Get README
            readme_content = ""
            for readme_name in ["README.md", "readme.md", "README.rst", "README"]:
                readme_url = f"{api_base}/contents/{readme_name}?ref={branch}"
                readme_response = await client.get(readme_url, headers=headers)
                if readme_response.status_code == 200:
                    readme_data = readme_response.json()
                    if readme_data.get("encoding") == "base64":
                        readme_content = base64.b64decode(readme_data["content"]).decode("utf-8", errors="ignore")
                    break

            # Get file tree
            tree_url = f"{api_base}/git/trees/{branch}?recursive=1"
            tree_response = await client.get(tree_url, headers=headers)

            structure = []
            key_files = []

            if tree_response.status_code == 200:
                tree_data = tree_response.json()

                for item in tree_data.get("tree", []):
                    if item["type"] == "blob":
                        structure.append(item["path"])

                        # Identify key files
                        filename = item["path"].lower()
                        if any(kw in filename for kw in ["main", "app", "index", "model", "train", "config"]):
                            if item["size"] < 100000:  # Skip large files
                                key_files.append({
                                    "path": item["path"],
                                    "size": item["size"]
                                })

            # Fetch content of key files (limit to prevent rate limiting)
            for i, kf in enumerate(key_files[:5]):
                content_url = f"{api_base}/contents/{kf['path']}?ref={branch}"
                content_response = await client.get(content_url, headers=headers)
                if content_response.status_code == 200:
                    content_data = content_response.json()
                    if content_data.get("encoding") == "base64":
                        key_files[i]["content"] = base64.b64decode(
                            content_data["content"]
                        ).decode("utf-8", errors="ignore")[:5000]

            return {
                "repo": f"{owner}/{repo}",
                "description": repo_data.get("description", ""),
                "language": repo_data.get("language", "Unknown"),
                "stars": repo_data.get("stargazers_count", 0),
                "forks": repo_data.get("forks_count", 0),
                "readme": readme_content[:10000],
                "structure": structure[:max_files],
                "key_files": key_files[:10],
                "topics": repo_data.get("topics", []),
                "url": repo_url
            }

    except Exception as e:
        logger.error(f"GitHub unpack error: {e}")
        return {"error": str(e)}


# ============ Content Fetching ============

async def fetch_url_content(url: str) -> Dict[str, Any]:
    """Fetch and extract content from URL"""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; SwarmResearch/1.0)",
            "Accept": "text/html,application/xhtml+xml"
        }

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                return {"error": f"HTTP {response.status_code}", "content": ""}

            html = response.text

            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, 'lxml')

                for element in soup(['script', 'style', 'nav', 'footer', 'header']):
                    element.decompose()

                title = soup.title.string if soup.title else ""

                article = soup.find('article') or soup.find('main')
                if article:
                    content = article.get_text(separator='\n', strip=True)
                else:
                    paragraphs = soup.find_all('p')
                    content = "\n\n".join([p.get_text(strip=True) for p in paragraphs[:20]])

                return {"title": title.strip(), "content": content[:8000], "error": None}

            except ImportError:
                title = re.search(r'<title[^>]*>([^<]+)</title>', html, re.IGNORECASE)
                content = re.sub(r'<[^>]+>', ' ', html)
                return {
                    "title": title.group(1) if title else "",
                    "content": content[:5000],
                    "error": None
                }

    except Exception as e:
        return {"error": str(e), "content": ""}


# ============ Synthesis ============

async def synthesize_research(query: str, findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Use heph7b to synthesize research findings"""
    try:
        # Build context from findings
        context_parts = []
        for i, f in enumerate(findings[:10], 1):
            context_parts.append(f"[{i}] {f.get('title', 'Untitled')}\n{f.get('snippet', '')[:300]}")

        context = "\n\n".join(context_parts)

        prompt = f"""You are a research analyst. Synthesize these findings into a coherent research brief.

QUERY: {query}

SOURCES:
{context}

Provide:
1. A 2-3 paragraph synthesis of the key findings
2. 3-5 key claims with high confidence
3. Any notable disagreements or gaps

Respond in JSON format:
{{
    "synthesis": "<your synthesis>",
    "key_claims": ["<claim 1>", "<claim 2>", ...],
    "gaps": ["<gap or uncertainty>", ...],
    "confidence": <0.0-1.0>
}}

JSON:"""

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": HEPH_MODEL,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 1024}
                }
            )

            if response.status_code == 200:
                data = response.json()
                text = data.get("response", "")

                # Parse JSON from response
                try:
                    start = text.find("{")
                    end = text.rfind("}") + 1
                    if start >= 0 and end > start:
                        result = json.loads(text[start:end])
                        return result
                except:
                    pass

                return {"synthesis": text[:1000], "key_claims": [], "confidence": 0.5}

            return {"synthesis": "", "key_claims": [], "confidence": 0.3}

    except Exception as e:
        logger.error(f"Synthesis error: {e}")
        return {"synthesis": f"Synthesis failed: {e}", "key_claims": [], "confidence": 0.2}


# ============ Storage ============

async def store_research(research_id: str, query: str, findings: List[Dict], synthesis: Dict) -> bool:
    """Store research results to SwarmApedia"""
    try:
        content = f"""Research: {query}

Synthesis:
{synthesis.get('synthesis', '')}

Key Claims:
{json.dumps(synthesis.get('key_claims', []), indent=2)}

Sources ({len(findings)}):
{json.dumps([{'title': f.get('title'), 'url': f.get('url')} for f in findings], indent=2)}
"""

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{NAS_URL}/api/remember",
                headers={"X-Swarm-Internal": INTERNAL_SECRET, "Content-Type": "application/json"},
                json={
                    "namespace": "research",
                    "key": research_id,
                    "content": content,
                    "tags": ["research", "synthesis", NODE_ID],
                    "ttl": None
                }
            )
            return response.status_code == 200
    except Exception as e:
        logger.error(f"Storage error: {e}")
        return False


# ============ API Endpoints ============

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "swarmresearch",
        "node_id": NODE_ID,
        "version": "1.0.0",
        "capabilities": ["search", "github_unpack", "arxiv", "synthesize"],
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/research", response_model=ResearchResult)
async def research(request: ResearchRequest, background_tasks: BackgroundTasks):
    """
    Main research endpoint.
    Searches multiple sources, fetches content, synthesizes findings.
    """
    research_id = f"research:{hashlib.sha256(request.query.encode()).hexdigest()[:12]}:{int(datetime.now().timestamp())}"

    logger.info(f"Research request: {request.query} (depth={request.depth}, sources={request.sources})")

    # Determine search depth
    max_per_source = {"quick": 3, "medium": 5, "deep": 10}.get(request.depth, 5)

    # Search sources in parallel
    search_tasks = []
    if "web" in request.sources:
        search_tasks.append(("web", search_duckduckgo(request.query, max_per_source)))
    if "arxiv" in request.sources:
        search_tasks.append(("arxiv", search_arxiv(request.query, max_per_source)))
    if "github" in request.sources:
        search_tasks.append(("github", search_github(request.query, max_per_source)))

    # Gather results
    all_findings = []
    sources_searched = []

    for source_name, task in search_tasks:
        try:
            results = await task
            all_findings.extend(results)
            sources_searched.append(source_name)
        except Exception as e:
            logger.error(f"Search error for {source_name}: {e}")

    # Synthesize if requested
    synthesis = None
    key_claims = []

    if request.synthesize and all_findings:
        synth_result = await synthesize_research(request.query, all_findings)
        synthesis = synth_result.get("synthesis", "")
        key_claims = synth_result.get("key_claims", [])

    # Store results
    stored = await store_research(research_id, request.query, all_findings, {"synthesis": synthesis, "key_claims": key_claims})

    return ResearchResult(
        query=request.query,
        sources_searched=sources_searched,
        results_found=len(all_findings),
        findings=all_findings,
        synthesis=synthesis,
        key_claims=key_claims,
        research_id=research_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        stored=stored
    )


@app.post("/github/unpack", response_model=GitHubUnpackResponse)
async def github_unpack(request: GitHubUnpackRequest, background_tasks: BackgroundTasks):
    """
    Unpack a GitHub repository.
    Gets README, structure, key files, and stores to SwarmApedia.
    """
    logger.info(f"Unpacking GitHub repo: {request.repo_url}")

    result = await unpack_github_repo(request.repo_url, request.branch, request.max_files)

    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])

    research_id = f"github:{result['repo'].replace('/', '_')}:{int(datetime.now().timestamp())}"

    # Store to NAS
    content = f"""GitHub Repository: {result['repo']}

Description: {result['description']}
Language: {result['language']}
Stars: {result['stars']}
Topics: {', '.join(result.get('topics', []))}

README:
{result['readme'][:5000]}

Structure ({len(result['structure'])} files):
{chr(10).join(result['structure'][:50])}
"""

    background_tasks.add_task(
        store_research,
        research_id,
        f"GitHub: {result['repo']}",
        [{"title": result['repo'], "url": request.repo_url}],
        {"synthesis": result['description'], "key_claims": result.get('topics', [])}
    )

    return GitHubUnpackResponse(
        repo=result['repo'],
        description=result['description'],
        language=result['language'],
        stars=result['stars'],
        files_analyzed=len(result['structure']),
        readme=result['readme'][:2000],
        structure=result['structure'][:30],
        key_files=[{"path": kf["path"], "preview": kf.get("content", "")[:500]} for kf in result['key_files']],
        research_id=research_id
    )


@app.post("/search")
async def search(request: SearchRequest):
    """Search a specific source"""
    if request.source == "web":
        results = await search_duckduckgo(request.query, request.max_results)
    elif request.source == "arxiv":
        results = await search_arxiv(request.query, request.max_results)
    elif request.source == "github":
        results = await search_github(request.query, request.max_results)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown source: {request.source}")

    return {"query": request.query, "source": request.source, "results": results}


@app.get("/stats")
async def stats():
    return {
        "node_id": NODE_ID,
        "version": "1.0.0",
        "capabilities": ["search", "github_unpack", "arxiv", "synthesize"],
        "nas_url": NAS_URL,
        "gateway_url": GATEWAY_URL,
        "ollama_url": OLLAMA_URL
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8440"))
    logger.info(f"Starting SwarmResearch v1.0.0 on port {port}")
    logger.info(f"Node ID: {NODE_ID}")
    uvicorn.run(app, host="0.0.0.0", port=port)
