"""
SwarmOrb - Perception Layer for Swarm Protocol
Runs on edge Bees (ZimaBoard, Jetson)
Handles intake, hashing, classification, routing, and URL unpacking

RULE 1: ALL KNOWLEDGE FLOWS THROUGH THE FORGE
Nothing enters memory raw.
"""
import hashlib
import httpx
import logging
import json
import os
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
NAS_URL = os.getenv("NAS_URL", "http://100.84.30.79:8402")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://100.69.222.16:8420")
NODE_ID = os.getenv("NODE_ID", "bee-01")
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "swarm-internal-2024")

app = FastAPI(
    title="SwarmOrb",
    description="Perception layer for Swarm Protocol with URL unpacking",
    version="1.1.0"
)

# CORS for browser access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Domain keywords for local classification
DOMAIN_KEYWORDS = {
    "medical": [
        "treatment", "diagnosis", "medication", "drug", "disease", "symptom",
        "patient", "clinical", "therapy", "dosage", "prescription", "medical",
        "health", "cancer", "diabetes", "cardiac", "surgery", "FDA", "pharma",
        "trial", "study", "patients", "doctors", "hospital"
    ],
    "legal": [
        "law", "legal", "regulation", "compliance", "statute", "liability",
        "contract", "lawsuit", "court", "attorney", "jurisdiction", "GDPR",
        "HIPAA", "SEC", "regulatory", "penalty", "enforcement"
    ],
    "financial": [
        "investment", "trading", "stock", "bond", "portfolio", "risk",
        "return", "market", "SEC", "fiduciary", "tax", "audit", "financial",
        "hedge", "derivative", "valuation", "crypto", "bitcoin", "ethereum"
    ],
    "technical": [
        "code", "programming", "software", "api", "database", "algorithm",
        "model", "training", "inference", "neural", "machine learning", "AI",
        "LLM", "GPT", "transformer", "python", "javascript"
    ],
    "research": [
        "paper", "arxiv", "study", "findings", "results", "methodology",
        "hypothesis", "experiment", "data", "analysis", "conclusion"
    ]
}


class IntakeRequest(BaseModel):
    content: str
    source: str = "unknown"
    content_type: str = "text"
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    priority: str = "normal"
    unpack_urls: bool = True  # Auto-fetch URL content


class IntakeResponse(BaseModel):
    intake_id: str
    content_hash: str
    timestamp: str
    domain: str
    confidence: float
    route: str
    node_id: str
    unpacked: bool = False
    unpacked_title: Optional[str] = None


class UnpackRequest(BaseModel):
    url: str
    tags: List[str] = Field(default_factory=list)
    priority: str = "normal"


class UnpackResponse(BaseModel):
    url: str
    title: str
    content: str
    domain: str
    source: str
    intake_id: str
    content_length: int


class QueryRequest(BaseModel):
    query: str
    context: Optional[str] = None


class ImageIntakeRequest(BaseModel):
    image: str  # Base64 encoded image
    caption: str = ""
    source: str = "unknown"
    tags: List[str] = Field(default_factory=list)
    priority: str = "normal"


class ImageIntakeResponse(BaseModel):
    intake_id: str
    content_hash: str
    timestamp: str
    domain: str
    has_ocr: bool
    ocr_text: Optional[str] = None
    node_id: str


def compute_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def is_url(text: str) -> bool:
    """Check if text is a URL"""
    url_pattern = re.compile(
        r'^https?://'
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
        r'localhost|'
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
        r'(?::\d+)?'
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    return bool(url_pattern.match(text.strip()))


def extract_urls(text: str) -> List[str]:
    """Extract all URLs from text"""
    url_pattern = re.compile(
        r'https?://'
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
        r'localhost|'
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
        r'(?::\d+)?'
        r'(?:/?|[/?]\S+)', re.IGNORECASE)
    return url_pattern.findall(text)


async def fetch_url_content(url: str) -> Dict[str, Any]:
    """Fetch and extract content from URL"""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; SwarmOrb/1.0; +https://swarmorb.eth)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        }

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url, headers=headers)

            if response.status_code != 200:
                return {"error": f"HTTP {response.status_code}", "content": "", "title": ""}

            html = response.text

            # Try to parse with BeautifulSoup
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, 'lxml')

                # Remove script and style elements
                for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
                    element.decompose()

                # Get title
                title = ""
                if soup.title:
                    title = soup.title.string or ""

                # Try to find main content
                content = ""

                # Twitter/X specific handling
                if 'twitter.com' in url or 'x.com' in url:
                    # Look for tweet text
                    tweet_divs = soup.find_all('div', {'data-testid': 'tweetText'})
                    if tweet_divs:
                        content = "\n\n".join([div.get_text(strip=True) for div in tweet_divs])
                    else:
                        # Fallback - get meta description
                        meta_desc = soup.find('meta', {'name': 'description'}) or soup.find('meta', {'property': 'og:description'})
                        if meta_desc:
                            content = meta_desc.get('content', '')

                # Article handling
                if not content:
                    # Try article tag
                    article = soup.find('article')
                    if article:
                        content = article.get_text(separator='\n', strip=True)
                    else:
                        # Try main tag
                        main = soup.find('main')
                        if main:
                            content = main.get_text(separator='\n', strip=True)
                        else:
                            # Fallback to body paragraphs
                            paragraphs = soup.find_all('p')
                            content = "\n\n".join([p.get_text(strip=True) for p in paragraphs[:20]])

                # Get meta description as fallback
                if not content:
                    meta_desc = soup.find('meta', {'name': 'description'}) or soup.find('meta', {'property': 'og:description'})
                    if meta_desc:
                        content = meta_desc.get('content', '')

                # Clean up content
                content = re.sub(r'\n{3,}', '\n\n', content)
                content = content[:10000]  # Limit content size

                return {
                    "title": title.strip(),
                    "content": content.strip(),
                    "error": None
                }

            except ImportError:
                # BeautifulSoup not available, use regex
                title_match = re.search(r'<title[^>]*>([^<]+)</title>', html, re.IGNORECASE)
                title = title_match.group(1) if title_match else ""

                # Strip HTML tags
                content = re.sub(r'<[^>]+>', ' ', html)
                content = re.sub(r'\s+', ' ', content)[:5000]

                return {
                    "title": title.strip(),
                    "content": content.strip(),
                    "error": None
                }

    except Exception as e:
        logger.error(f"URL fetch error: {e}")
        return {"error": str(e), "content": "", "title": ""}


def classify_domain(text: str) -> tuple:
    """Local domain classification"""
    text_lower = text.lower()
    scores = {}

    for domain, keywords in DOMAIN_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in text_lower)
        scores[domain] = score

    max_score = max(scores.values()) if scores else 0
    if max_score == 0:
        return "general", 0.5

    domain = max(scores, key=scores.get)
    confidence = min(0.9, 0.5 + (max_score * 0.1))
    return domain, confidence


def is_high_stakes(domain: str) -> bool:
    """Check if domain requires consensus"""
    return domain in ["medical", "legal", "financial"]


async def store_to_nas(
    content: str,
    content_hash: str,
    domain: str,
    source: str,
    tags: List[str],
    metadata: Dict[str, Any]
) -> bool:
    """Store content to SwarmApedia via NAS"""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{NAS_URL}/api/remember",
                headers={
                    "X-Swarm-Internal": INTERNAL_SECRET,
                    "Content-Type": "application/json"
                },
                json={
                    "namespace": f"intake:{domain}",
                    "key": content_hash[:16],
                    "content": content,
                    "tags": tags + [domain, source, NODE_ID],
                    "ttl": None
                }
            )
            return response.status_code == 200
    except Exception as e:
        logger.error(f"NAS store error: {e}")
        return False


async def forward_to_gateway(query: str, context: str = "") -> Dict[str, Any]:
    """Forward query to gateway for consensus processing"""
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                f"{GATEWAY_URL}/v1/query",
                headers={"Content-Type": "application/json"},
                json={"query": query}
            )
            if response.status_code == 200:
                return response.json()
            return {"error": f"Gateway returned {response.status_code}"}
    except Exception as e:
        logger.error(f"Gateway forward error: {e}")
        return {"error": str(e)}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "swarmorb",
        "node_id": NODE_ID,
        "version": "1.1.0",
        "capabilities": ["intake", "unpack", "classify"],
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/intake", response_model=IntakeResponse)
async def intake(request: IntakeRequest, background_tasks: BackgroundTasks):
    """
    Primary intake endpoint.
    Hashes, timestamps, classifies, and routes incoming content.
    Auto-unpacks URLs if enabled.
    """
    content = request.content.strip()
    unpacked = False
    unpacked_title = None
    original_url = None

    # Check if content is a URL and should be unpacked
    if request.unpack_urls and is_url(content):
        original_url = content
        logger.info(f"Unpacking URL: {content}")

        fetched = await fetch_url_content(content)
        if fetched["content"]:
            unpacked_title = fetched["title"]
            content = f"Title: {fetched['title']}\n\nURL: {original_url}\n\n{fetched['content']}"
            unpacked = True

            # Auto-detect source from URL
            parsed = urlparse(original_url)
            if 'twitter.com' in parsed.netloc or 'x.com' in parsed.netloc:
                request.source = 'x.com'
            elif 'arxiv.org' in parsed.netloc:
                request.source = 'arxiv'
            elif 'github.com' in parsed.netloc:
                request.source = 'github'
            else:
                request.source = parsed.netloc

    # Hash and timestamp
    content_hash = compute_hash(content)
    timestamp = datetime.now(timezone.utc).isoformat()
    intake_id = f"{NODE_ID}:{content_hash[:12]}:{int(datetime.now().timestamp())}"

    # Classify domain
    domain, confidence = classify_domain(content)

    logger.info(f"Intake {intake_id}: domain={domain}, confidence={confidence:.2f}, unpacked={unpacked}")

    # Determine routing
    if is_high_stakes(domain) and request.priority in ["high", "critical"]:
        route = "escalated"
        background_tasks.add_task(
            forward_to_gateway,
            content[:1000],
            json.dumps(request.metadata)
        )
    else:
        route = "stored"

    # Store to NAS
    metadata = {
        **request.metadata,
        "intake_id": intake_id,
        "classified_domain": domain,
        "classification_confidence": confidence,
        "orb_node": NODE_ID,
        "intake_timestamp": timestamp,
        "unpacked": unpacked,
        "original_url": original_url
    }

    background_tasks.add_task(
        store_to_nas,
        content,
        content_hash,
        domain,
        request.source,
        request.tags,
        metadata
    )

    return IntakeResponse(
        intake_id=intake_id,
        content_hash=content_hash,
        timestamp=timestamp,
        domain=domain,
        confidence=confidence,
        route=route,
        node_id=NODE_ID,
        unpacked=unpacked,
        unpacked_title=unpacked_title
    )


@app.post("/unpack", response_model=UnpackResponse)
async def unpack_url(request: UnpackRequest, background_tasks: BackgroundTasks):
    """
    Dedicated URL unpacking endpoint.
    Fetches URL, extracts content, classifies, and stores.
    """
    url = request.url.strip()

    if not is_url(url):
        raise HTTPException(status_code=400, detail="Invalid URL")

    logger.info(f"Unpacking: {url}")

    # Fetch content
    fetched = await fetch_url_content(url)

    if fetched.get("error"):
        raise HTTPException(status_code=502, detail=f"Could not fetch URL: {fetched['error']}")

    if not fetched["content"]:
        raise HTTPException(status_code=502, detail="No content extracted from URL")

    # Build full content
    content = f"Title: {fetched['title']}\n\nURL: {url}\n\n{fetched['content']}"

    # Detect source
    parsed = urlparse(url)
    source = parsed.netloc

    # Classify
    domain, confidence = classify_domain(content)

    # Hash and store
    content_hash = compute_hash(content)
    timestamp = datetime.now(timezone.utc).isoformat()
    intake_id = f"{NODE_ID}:{content_hash[:12]}:{int(datetime.now().timestamp())}"

    # Store to NAS
    background_tasks.add_task(
        store_to_nas,
        content,
        content_hash,
        domain,
        source,
        request.tags + ["unpacked"],
        {
            "intake_id": intake_id,
            "original_url": url,
            "unpacked_title": fetched["title"],
            "domain": domain,
            "confidence": confidence,
            "orb_node": NODE_ID
        }
    )

    return UnpackResponse(
        url=url,
        title=fetched["title"],
        content=fetched["content"][:500] + "..." if len(fetched["content"]) > 500 else fetched["content"],
        domain=domain,
        source=source,
        intake_id=intake_id,
        content_length=len(fetched["content"])
    )


@app.post("/intake/image", response_model=ImageIntakeResponse)
async def intake_image(request: ImageIntakeRequest, background_tasks: BackgroundTasks):
    """
    Image intake endpoint.
    Accepts base64 images, stores them, optionally runs OCR.
    """
    import base64

    # Validate and decode image
    try:
        # Handle data URL format
        if request.image.startswith('data:'):
            header, encoded = request.image.split(',', 1)
        else:
            encoded = request.image

        image_data = base64.b64decode(encoded)
        image_hash = hashlib.sha256(image_data).hexdigest()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image data: {e}")

    timestamp = datetime.now(timezone.utc).isoformat()
    intake_id = f"{NODE_ID}:img:{image_hash[:12]}:{int(datetime.now().timestamp())}"

    # Classify based on caption or tags
    if request.caption:
        domain, confidence = classify_domain(request.caption)
    elif request.tags:
        domain, confidence = classify_domain(" ".join(request.tags))
    else:
        domain, confidence = "general", 0.5

    logger.info(f"Image intake {intake_id}: domain={domain}, size={len(image_data)} bytes")

    # Store image metadata to NAS (image binary stored separately or as base64)
    content = f"[IMAGE]\n\nCaption: {request.caption}\nHash: {image_hash}\nSize: {len(image_data)} bytes\nTags: {', '.join(request.tags)}"

    background_tasks.add_task(
        store_to_nas,
        content,
        image_hash,
        domain,
        request.source,
        request.tags + ["image"],
        {
            "intake_id": intake_id,
            "image_hash": image_hash,
            "image_size": len(image_data),
            "caption": request.caption,
            "domain": domain,
            "orb_node": NODE_ID
        }
    )

    return ImageIntakeResponse(
        intake_id=intake_id,
        content_hash=image_hash,
        timestamp=timestamp,
        domain=domain,
        has_ocr=False,
        ocr_text=None,
        node_id=NODE_ID
    )


@app.post("/query")
async def query(request: QueryRequest):
    """Forward query to gateway for processing."""
    return await forward_to_gateway(request.query, request.context or "")


@app.get("/stats")
async def stats():
    return {
        "node_id": NODE_ID,
        "version": "1.1.0",
        "capabilities": ["intake", "unpack", "classify", "route"],
        "nas_url": NAS_URL,
        "gateway_url": GATEWAY_URL
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8430"))
    logger.info(f"Starting SwarmOrb v1.1.0 on port {port}")
    logger.info(f"Node ID: {NODE_ID}")
    logger.info(f"NAS: {NAS_URL}")
    logger.info(f"Gateway: {GATEWAY_URL}")
    uvicorn.run(app, host="0.0.0.0", port=port)
