"""
Mobile Intake Routes
Simple web interface for iPhone/mobile content capture
"""
from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from datetime import datetime, timezone
import httpx
import hashlib
import logging

logger = logging.getLogger(__name__)

router = APIRouter(tags=["intake"])

# SwarmOrb endpoint (bee-01 or local)
SWARMORB_URL = "http://100.118.154.6:8430"

INTAKE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>SwarmOrb Intake</title>
    <style>
        * {
            box-sizing: border-box;
            -webkit-tap-highlight-color: transparent;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'SF Pro', 'Segoe UI', Roboto, sans-serif;
            background: #0a0a0a;
            color: #e0e0e0;
            margin: 0;
            padding: 16px;
            min-height: 100vh;
        }
        .container {
            max-width: 500px;
            margin: 0 auto;
        }
        .header {
            text-align: center;
            margin-bottom: 24px;
        }
        .logo {
            font-size: 48px;
            margin-bottom: 8px;
        }
        h1 {
            font-size: 24px;
            font-weight: 600;
            margin: 0;
            color: #fff;
        }
        .subtitle {
            font-size: 14px;
            color: #888;
            margin-top: 4px;
        }
        .form-group {
            margin-bottom: 16px;
        }
        label {
            display: block;
            font-size: 14px;
            font-weight: 500;
            margin-bottom: 8px;
            color: #aaa;
        }
        textarea {
            width: 100%;
            min-height: 150px;
            padding: 12px;
            border: 1px solid #333;
            border-radius: 12px;
            background: #1a1a1a;
            color: #fff;
            font-size: 16px;
            resize: vertical;
            font-family: inherit;
        }
        textarea:focus {
            outline: none;
            border-color: #f7931a;
        }
        input[type="text"] {
            width: 100%;
            padding: 12px;
            border: 1px solid #333;
            border-radius: 12px;
            background: #1a1a1a;
            color: #fff;
            font-size: 16px;
        }
        input[type="text"]:focus {
            outline: none;
            border-color: #f7931a;
        }
        .tags-input {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 8px;
        }
        .tag {
            background: #2a2a2a;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 14px;
            cursor: pointer;
            transition: all 0.2s;
        }
        .tag.selected {
            background: #f7931a;
            color: #000;
        }
        .priority-select {
            display: flex;
            gap: 8px;
            margin-top: 8px;
        }
        .priority-btn {
            flex: 1;
            padding: 10px;
            border: 1px solid #333;
            border-radius: 8px;
            background: #1a1a1a;
            color: #888;
            font-size: 14px;
            cursor: pointer;
            transition: all 0.2s;
        }
        .priority-btn.selected {
            border-color: #f7931a;
            color: #f7931a;
        }
        .priority-btn.high.selected {
            border-color: #ff4444;
            color: #ff4444;
        }
        .submit-btn {
            width: 100%;
            padding: 16px;
            border: none;
            border-radius: 12px;
            background: linear-gradient(135deg, #f7931a, #ff6b00);
            color: #000;
            font-size: 18px;
            font-weight: 600;
            cursor: pointer;
            margin-top: 24px;
            transition: transform 0.2s, opacity 0.2s;
        }
        .submit-btn:active {
            transform: scale(0.98);
        }
        .submit-btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }
        .result {
            margin-top: 24px;
            padding: 16px;
            border-radius: 12px;
            display: none;
        }
        .result.success {
            background: #1a3a1a;
            border: 1px solid #2a5a2a;
            display: block;
        }
        .result.error {
            background: #3a1a1a;
            border: 1px solid #5a2a2a;
            display: block;
        }
        .result-title {
            font-weight: 600;
            margin-bottom: 8px;
        }
        .result-detail {
            font-size: 14px;
            color: #aaa;
            word-break: break-all;
        }
        .quick-actions {
            display: flex;
            gap: 8px;
            margin-top: 16px;
        }
        .quick-btn {
            flex: 1;
            padding: 12px;
            border: 1px solid #333;
            border-radius: 8px;
            background: #1a1a1a;
            color: #888;
            font-size: 14px;
            cursor: pointer;
        }
        .stats {
            text-align: center;
            margin-top: 32px;
            padding-top: 16px;
            border-top: 1px solid #222;
            font-size: 12px;
            color: #666;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="logo">🐝</div>
            <h1>SwarmOrb Intake</h1>
            <div class="subtitle">Capture knowledge for the Swarm</div>
        </div>

        <form id="intakeForm">
            <div class="form-group">
                <label>Content</label>
                <textarea id="content" name="content" placeholder="Paste tweet, article, insight..." required></textarea>
            </div>

            <div class="form-group">
                <label>Source</label>
                <input type="text" id="source" name="source" placeholder="x.com, article, thought..." value="mobile">
            </div>

            <div class="form-group">
                <label>Tags</label>
                <div class="tags-input">
                    <span class="tag" data-tag="research">research</span>
                    <span class="tag" data-tag="alpha">alpha</span>
                    <span class="tag" data-tag="medical">medical</span>
                    <span class="tag" data-tag="ai">ai</span>
                    <span class="tag" data-tag="crypto">crypto</span>
                    <span class="tag" data-tag="insight">insight</span>
                </div>
            </div>

            <div class="form-group">
                <label>Priority</label>
                <div class="priority-select">
                    <button type="button" class="priority-btn selected" data-priority="normal">Normal</button>
                    <button type="button" class="priority-btn high" data-priority="high">High</button>
                    <button type="button" class="priority-btn" data-priority="critical">Critical</button>
                </div>
            </div>

            <button type="submit" class="submit-btn" id="submitBtn">
                ⚡ Submit to Swarm
            </button>
        </form>

        <div id="result" class="result">
            <div class="result-title" id="resultTitle"></div>
            <div class="result-detail" id="resultDetail"></div>
        </div>

        <div class="quick-actions">
            <button class="quick-btn" onclick="clearForm()">Clear</button>
            <button class="quick-btn" onclick="pasteClipboard()">Paste</button>
        </div>

        <div class="stats">
            Node: bee-01 | Gateway: swarmi2a.quantumrails.io
        </div>
    </div>

    <script>
        const form = document.getElementById('intakeForm');
        const content = document.getElementById('content');
        const source = document.getElementById('source');
        const submitBtn = document.getElementById('submitBtn');
        const result = document.getElementById('result');
        const resultTitle = document.getElementById('resultTitle');
        const resultDetail = document.getElementById('resultDetail');

        let selectedTags = [];
        let selectedPriority = 'normal';

        // Tag selection
        document.querySelectorAll('.tag').forEach(tag => {
            tag.addEventListener('click', () => {
                tag.classList.toggle('selected');
                const tagName = tag.dataset.tag;
                if (selectedTags.includes(tagName)) {
                    selectedTags = selectedTags.filter(t => t !== tagName);
                } else {
                    selectedTags.push(tagName);
                }
            });
        });

        // Priority selection
        document.querySelectorAll('.priority-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.priority-btn').forEach(b => b.classList.remove('selected'));
                btn.classList.add('selected');
                selectedPriority = btn.dataset.priority;
            });
        });

        // Form submission
        form.addEventListener('submit', async (e) => {
            e.preventDefault();

            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';

            try {
                const response = await fetch('/intake/submit', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        content: content.value,
                        source: source.value || 'mobile',
                        tags: selectedTags,
                        priority: selectedPriority
                    })
                });

                const data = await response.json();

                if (response.ok) {
                    result.className = 'result success';
                    resultTitle.textContent = '✓ Captured';
                    resultDetail.textContent = `Domain: ${data.domain} | Route: ${data.route} | ID: ${data.intake_id}`;

                    // Clear form on success
                    content.value = '';
                    selectedTags = [];
                    document.querySelectorAll('.tag').forEach(t => t.classList.remove('selected'));
                } else {
                    result.className = 'result error';
                    resultTitle.textContent = '✗ Failed';
                    resultDetail.textContent = data.error || 'Unknown error';
                }
            } catch (err) {
                result.className = 'result error';
                resultTitle.textContent = '✗ Error';
                resultDetail.textContent = err.message;
            }

            submitBtn.disabled = false;
            submitBtn.textContent = '⚡ Submit to Swarm';
        });

        function clearForm() {
            content.value = '';
            source.value = 'mobile';
            selectedTags = [];
            selectedPriority = 'normal';
            document.querySelectorAll('.tag').forEach(t => t.classList.remove('selected'));
            document.querySelectorAll('.priority-btn').forEach(b => b.classList.remove('selected'));
            document.querySelector('.priority-btn[data-priority="normal"]').classList.add('selected');
            result.className = 'result';
        }

        async function pasteClipboard() {
            try {
                const text = await navigator.clipboard.readText();
                content.value = text;
            } catch (err) {
                alert('Could not access clipboard');
            }
        }

        // Auto-detect source from content
        content.addEventListener('input', () => {
            const text = content.value.toLowerCase();
            if (text.includes('twitter.com') || text.includes('x.com')) {
                source.value = 'x.com';
            } else if (text.includes('arxiv.org')) {
                source.value = 'arxiv';
            } else if (text.includes('github.com')) {
                source.value = 'github';
            }
        });

        // Check for shared content in URL params
        const urlParams = new URLSearchParams(window.location.search);
        const sharedText = urlParams.get('text');
        const sharedUrl = urlParams.get('url');
        if (sharedText) {
            content.value = sharedText;
        }
        if (sharedUrl) {
            content.value = (content.value ? content.value + '\\n\\n' : '') + sharedUrl;
            source.value = new URL(sharedUrl).hostname;
        }
    </script>
</body>
</html>
"""

@router.get("/intake", response_class=HTMLResponse)
async def intake_page():
    """Mobile-friendly intake page"""
    return INTAKE_HTML


@router.post("/intake/submit")
async def intake_submit(request: Request):
    """Submit content to SwarmOrb"""
    try:
        data = await request.json()
        content = data.get("content", "").strip()
        source = data.get("source", "mobile")
        tags = data.get("tags", [])
        priority = data.get("priority", "normal")

        if not content:
            raise HTTPException(status_code=400, detail="Content is required")

        # Forward to SwarmOrb (bee-01)
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{SWARMORB_URL}/intake",
                json={
                    "content": content,
                    "source": source,
                    "tags": tags,
                    "priority": priority,
                    "metadata": {
                        "intake_source": "mobile_web",
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                }
            )

            if response.status_code == 200:
                result = response.json()
                return JSONResponse(result)
            else:
                return JSONResponse(
                    {"error": f"SwarmOrb returned {response.status_code}"},
                    status_code=502
                )

    except httpx.RequestError as e:
        logger.error(f"SwarmOrb connection error: {e}")
        return JSONResponse(
            {"error": "Could not connect to SwarmOrb"},
            status_code=503
        )
    except Exception as e:
        logger.error(f"Intake error: {e}")
        return JSONResponse(
            {"error": str(e)},
            status_code=500
        )


@router.get("/intake/shortcut")
async def shortcut_endpoint(text: str = "", url: str = "", title: str = ""):
    """
    Endpoint for iOS Shortcut - accepts GET with query params
    Easier to configure in Shortcuts app
    """
    content_parts = []
    if title:
        content_parts.append(f"Title: {title}")
    if text:
        content_parts.append(text)
    if url:
        content_parts.append(f"URL: {url}")

    content = "\n\n".join(content_parts)

    if not content.strip():
        return JSONResponse({"error": "No content provided"}, status_code=400)

    # Detect source from URL
    source = "mobile"
    if url:
        if "twitter.com" in url or "x.com" in url:
            source = "x.com"
        elif "arxiv.org" in url:
            source = "arxiv"
        else:
            try:
                from urllib.parse import urlparse
                source = urlparse(url).netloc
            except:
                pass

    # Forward to SwarmOrb
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{SWARMORB_URL}/intake",
                json={
                    "content": content,
                    "source": source,
                    "tags": ["shortcut", "mobile"],
                    "priority": "normal",
                    "metadata": {
                        "intake_source": "ios_shortcut",
                        "original_url": url,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                }
            )

            if response.status_code == 200:
                result = response.json()
                return JSONResponse({
                    "status": "captured",
                    "domain": result.get("domain"),
                    "id": result.get("intake_id")
                })
            else:
                return JSONResponse({"error": "SwarmOrb error"}, status_code=502)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
