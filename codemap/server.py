"""FastAPI server — codebase scan jobs + Q&A endpoint + artifact serving."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from codemap.client import MiMoClient
from codemap.config import settings
from codemap.pipeline import Pipeline
from codemap.renderer import render_artifact
from codemap.tracker import TokenTracker


tracker = TokenTracker(
    daily_budget=settings.daily_token_budget,
    persist_path="output/.tokens.json",
)
client = MiMoClient(
    api_key=settings.mimo_api_key,
    base_url=settings.mimo_base_url,
    model=settings.mimo_model,
)
pipeline = Pipeline(client, tracker)


class ScanRequest(BaseModel):
    target: str = Field(..., min_length=2)
    depth: str = "standard"
    lang: str = "auto"


class QARequest(BaseModel):
    question: str
    context: str = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path("output").mkdir(exist_ok=True)
    yield


app = FastAPI(
    title="CodeMap",
    description="Multi-agent codebase architecture engine — turn any repo into an interactive HTML map.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origins],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def root_page():
    """Linear-styled landing UI."""
    return """<!DOCTYPE html><html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CodeMap · Architecture Engine</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;510;590&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root {
  --bg-canvas: #08090a; --bg-panel: #0f1011; --bg-surface: #191a1b;
  --text-primary: #f7f8f8; --text-secondary: #d0d6e0; --text-tertiary: #8a8f98; --text-quaternary: #62666d;
  --accent: #7170ff; --accent-hover: #828fff; --accent-bg: #5e6ad2;
  --border-subtle: rgba(255,255,255,0.05); --border-standard: rgba(255,255,255,0.08);
  --surface-translucent: rgba(255,255,255,0.02); --surface-translucent-hover: rgba(255,255,255,0.04);
  --font-sans: 'Inter', system-ui, -apple-system, sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; height: 100%; }
body {
  font-family: var(--font-sans); background: var(--bg-canvas); color: var(--text-primary);
  line-height: 1.5; -webkit-font-smoothing: antialiased;
  display: flex; flex-direction: column; min-height: 100vh;
}
.bg-glow {
  position: fixed; top: -200px; left: 50%; transform: translateX(-50%);
  width: 900px; height: 500px;
  background: radial-gradient(ellipse at center, rgba(113,112,255,0.12), transparent 60%);
  pointer-events: none; z-index: 0;
}
.wrap { max-width: 720px; margin: 0 auto; padding: 80px 32px 40px; position: relative; z-index: 1; flex: 1; width: 100%; }
.brand {
  display: inline-flex; align-items: center; gap: 10px; color: var(--text-tertiary);
  font-size: 13px; font-weight: 510; letter-spacing: -0.13px; margin-bottom: 32px; text-transform: uppercase;
}
.brand .logo { color: var(--accent); font-size: 18px; }
h1 { font-size: 48px; font-weight: 510; line-height: 1.05; letter-spacing: -1.056px; margin: 0 0 16px; }
.tagline { color: var(--text-tertiary); font-size: 18px; line-height: 1.5; margin: 0 0 40px; max-width: 580px; }
.tagline strong { color: var(--text-secondary); font-weight: 510; }
.form-card {
  background: var(--bg-panel); border: 1px solid var(--border-standard);
  border-radius: 12px; padding: 24px;
  box-shadow: rgba(0,0,0,0.2) 0px 0px 0px 1px, rgba(0,0,0,0.4) 0px 8px 24px;
}
.form-label {
  display: block; font-size: 12px; font-weight: 510; text-transform: uppercase;
  letter-spacing: 0.4px; color: var(--text-tertiary); margin-bottom: 8px;
}
input[type=text] {
  width: 100%; background: var(--bg-canvas); color: var(--text-primary);
  border: 1px solid var(--border-standard); padding: 12px 14px; border-radius: 8px;
  font: 400 16px var(--font-sans); letter-spacing: -0.165px; outline: none;
  transition: border-color 120ms ease;
}
input[type=text]:focus { border-color: var(--accent); }
input[type=text]::placeholder { color: var(--text-quaternary); }
.depth-row { display: flex; gap: 8px; margin: 16px 0 20px; flex-wrap: wrap; }
.depth-pill {
  background: var(--surface-translucent); border: 1px solid var(--border-standard);
  color: var(--text-secondary); padding: 8px 14px; border-radius: 6px; cursor: pointer;
  font: 510 13px var(--font-sans); transition: all 120ms ease; flex: 1; min-width: 120px; text-align: center;
}
.depth-pill:hover { background: var(--surface-translucent-hover); color: var(--text-primary); }
.depth-pill.active { border-color: var(--accent); background: rgba(113,112,255,0.1); color: var(--accent); }
.depth-pill .duration { display: block; font-size: 11px; font-weight: 400; color: var(--text-quaternary); margin-top: 2px; }
.depth-pill.active .duration { color: var(--accent); opacity: 0.8; }
.cta {
  background: var(--accent-bg); color: var(--text-primary); border: 1px solid var(--accent-bg);
  padding: 12px 24px; border-radius: 8px; cursor: pointer;
  font: 510 15px var(--font-sans); width: 100%; transition: background 120ms ease;
}
.cta:hover { background: var(--accent-hover); border-color: var(--accent-hover); }
.cta:disabled { opacity: 0.5; cursor: not-allowed; }
.status { margin-top: 16px; color: var(--text-tertiary); font: 400 13px var(--font-mono); min-height: 20px; }
.status .step.done { color: #10b981; }
#resultFrame { width: 100%; height: 75vh; min-height: 500px; border: 0; background: #0c0d10; display: block; margin-top: 24px; border-radius: 12px; }
.examples { margin-top: 32px; padding-top: 24px; border-top: 1px solid var(--border-subtle); }
.examples-title {
  font-size: 12px; font-weight: 510; text-transform: uppercase;
  letter-spacing: 0.4px; color: var(--text-tertiary); margin-bottom: 12px;
}
.example-list { display: flex; flex-direction: column; gap: 6px; }
.example-list a {
  color: var(--text-secondary); text-decoration: none; font-size: 14px; padding: 8px 12px;
  border-radius: 6px; border: 1px solid transparent; cursor: pointer; transition: all 120ms ease;
  display: flex; align-items: center; gap: 8px;
}
.example-list a:hover { background: var(--surface-translucent); border-color: var(--border-standard); color: var(--text-primary); }
.example-list a::before { content: '→'; color: var(--text-quaternary); font-family: var(--font-mono); }
footer { padding: 24px 32px; color: var(--text-quaternary); font-size: 12px; text-align: center; border-top: 1px solid var(--border-subtle); }
</style>
</head><body>
<div class="bg-glow"></div>
<div class="wrap">
  <div class="brand"><span class="logo">🗺️</span> CodeMap · Architecture Engine</div>
  <h1>Map any codebase into an interactive architecture artifact.</h1>
  <p class="tagline">Point CodeMap at a repo. Get a standalone HTML file with a <strong>dependency graph, traced flows, named domain concepts, and a senior-engineer writeup</strong>. Powered by 7 multi-agent passes on MiMo.</p>
  <div class="form-card">
    <label class="form-label" for="target">Target — local path or GitHub URL</label>
    <input type="text" id="target" placeholder="https://github.com/user/repo  or  /path/to/local/repo" autofocus>
    <div class="depth-row">
      <div class="depth-pill" data-depth="quick">quick<span class="duration">~30s · 60 files</span></div>
      <div class="depth-pill active" data-depth="standard">standard<span class="duration">~90s · 200 files</span></div>
      <div class="depth-pill" data-depth="deep">deep<span class="duration">~3min · 600 files</span></div>
    </div>
    <button class="cta" id="run">Analyze repository</button>
    <div class="status" id="status"></div>
    <iframe id="resultFrame" style="display:none"></iframe>
    <div class="examples">
      <div class="examples-title">Examples</div>
      <div class="example-list">
        <a data-target="https://github.com/tiangolo/fastapi">tiangolo/fastapi</a>
        <a data-target="https://github.com/encode/httpx">encode/httpx</a>
        <a data-target="https://github.com/openai/openai-python">openai/openai-python</a>
      </div>
    </div>
  </div>
</div>
<footer>CodeMap · 7-agent codebase architecture engine on MiMo</footer>
<script>
let depth = 'standard';
document.querySelectorAll('.depth-pill').forEach(p => p.addEventListener('click', () => {
  document.querySelectorAll('.depth-pill').forEach(x => x.classList.remove('active'));
  p.classList.add('active');
  depth = p.getAttribute('data-depth');
}));
document.querySelectorAll('.example-list a').forEach(a => a.addEventListener('click', e => {
  e.preventDefault();
  document.getElementById('target').value = a.getAttribute('data-target');
}));
document.getElementById('run').addEventListener('click', async () => {
  const target = document.getElementById('target').value.trim();
  if (!target) return;
  const btn = document.getElementById('run');
  const status = document.getElementById('status');
  const frame = document.getElementById('resultFrame');
  btn.disabled = true; btn.textContent = 'Analyzing…';
  status.textContent = 'Loading repo and running 7-agent pipeline…';
  frame.style.display = 'none';
  try {
    const r = await fetch('/api/scan', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({target, depth, lang: 'auto'}),
    });
    if (!r.ok) {
      const t = await r.text();
      status.innerHTML = '<span style="color:#ef4444">Error: '+t+'</span>';
      btn.disabled = false; btn.textContent = 'Analyze repository';
      return;
    }
    const html = await r.text();
    const blob = new Blob([html], {type: 'text/html'});
    frame.src = URL.createObjectURL(blob);
    frame.style.display = 'block';
    status.innerHTML = '<span class="step done">✓ Done — scroll to view artifact below</span>';
  } catch (e) {
    status.innerHTML = '<span style="color:#ef4444">Failed: '+e+'</span>';
  }
  btn.disabled = false; btn.textContent = 'Analyze repository';
});
</script>
</body></html>"""


@app.post("/api/scan")
async def scan_repo(req: ScanRequest):
    """Run the pipeline on a repo and return rendered HTML."""
    result = await pipeline.run(req.target, depth=req.depth, lang=req.lang)
    if result.get("error") and not result.get("article_md"):
        raise HTTPException(status_code=400, detail=result["error"])
    return HTMLResponse(content=render_artifact(result))


@app.post("/api/qa")
async def qa(req: QARequest):
    """Answer a question against an analyzed repo's context."""
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Empty question")
    resp = await client.chat(
        messages=[
            {"role": "user", "content": f"Context:\n{req.context}\n\nQuestion: {req.question}"}
        ],
        system="You are a senior engineer answering questions about a codebase using the provided context. Be concrete and cite filenames when possible.",
        temperature=0.4,
        max_tokens=900,
    )
    return JSONResponse(
        content={
            "answer": resp.get("content") or "",
            "tokens": resp.get("tokens", {}).get("total", 0),
            "error": resp.get("error"),
        }
    )


@app.get("/api/stats")
def get_stats():
    return tracker.stats()
