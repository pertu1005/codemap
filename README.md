# 🗺️ CodeMap

**Multi-Agent Codebase Architecture Engine — turn any repository into a self-contained interactive HTML architecture map.**

![CodeMap](https://img.shields.io/badge/AI-MiMo%20v2.5-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Pipeline](https://img.shields.io/badge/agents-7-orange)

## What is CodeMap?

You point CodeMap at a repository (local path or GitHub URL). It returns a **standalone HTML file** containing:

- A long-form architecture writeup that explains how the codebase actually works
- An interactive D3 force-graph dependency map (drag, zoom, click → highlight related modules)
- Mermaid sequence diagrams auto-generated for the most important request flows
- A concept matrix grouping files by domain role
- A drill-down panel that shows extracted symbols and call edges per file

It's a senior engineer's onboarding doc, custom-written for any repo, in 60 seconds.

## 🧠 Why It Burns Tokens

CodeMap runs a **7-agent reasoning pipeline** for every repository:

1. **Indexer** — walks the tree, normalizes file metadata, classifies file role
2. **Reader × N** (parallel) — reads each file in chunks, summarizes intent + symbols
3. **DependencyMapper** — builds the cross-file import / call graph from symbols
4. **FlowTracer** — traces 1-3 end-to-end request lifecycles (HTTP → handler → DB)
5. **ConceptExtractor** — names domain concepts that span multiple files
6. **ArchWriter** — writes the long-form architecture doc with citations to files
7. **Compiler** — renders the standalone HTML artifact with diagrams

A typical run on a 200-file repository consumes 100-400K tokens.
CI usage on every PR easily hits 10-50M tokens per day.

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                         CodeMap Core                         │
└──────────────────────────────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        │                       │                       │
   ┌────▼─────┐           ┌─────▼──────┐         ┌──────▼──────┐
   │ Indexer  │           │  Reader    │         │ DepMapper   │
   │ (Agent 1)│           │  × N par   │         │ (Agent 3)   │
   └────┬─────┘           └─────┬──────┘         └──────┬──────┘
        │                       │                       │
        └───────────────────────┼───────────────────────┘
                                │
        ┌───────────────────────┼────────────────────────┐
        │                       │                        │
   ┌────▼────────┐         ┌────▼───────┐         ┌──────▼──────┐
   │ FlowTracer  │         │ ConceptExt │         │ ArchWriter  │
   │ (Agent 4)   │         │ (Agent 5)  │         │ (Agent 6)   │
   └─────────────┘         └────────────┘         └──────┬──────┘
                                                         │
                                                  ┌──────▼──────┐
                                                  │  Compiler   │
                                                  │ (Agent 7)   │
                                                  │ → HTML out  │
                                                  └─────────────┘
```

## 🚀 Quick Start

### Install

```bash
pip install -r requirements.txt
cp .env.example .env  # add your MiMo API key
```

### CLI

```bash
# Local repo
codemap scan /path/to/repo -o output/myrepo.html

# Public GitHub URL (clones to temp dir)
codemap scan https://github.com/user/repo -o output/repo.html

# Open in browser
xdg-open output/myrepo.html
```

### Server (interactive UI)

```bash
uvicorn codemap.server:app --reload --port 8001
# Visit http://localhost:8001
```

### API

```bash
curl -X POST http://localhost:8001/api/scan \
  -H "Content-Type: application/json" \
  -d '{"target": "https://github.com/user/repo", "depth": "standard"}'
```

## 📡 API

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/scan` | Run the 7-agent pipeline, return HTML artifact |
| POST | `/api/qa` | Q&A against an analyzed repo's context |
| GET  | `/api/jobs/{id}` | Poll job status (deep mode) |
| GET  | `/api/stats` | Token usage, runs, cost |

## ⚙️ Config

```env
MIMO_API_KEY=xmm_...
MIMO_BASE_URL=https://api.xiaomimimo.com/v1
MIMO_MODEL=mimo-v2.5-pro
DEPTH=standard       # quick | standard | deep
MAX_FILES_PER_PASS=40
DAILY_TOKEN_BUDGET=10000000
```

## 🎨 Output Anatomy

Every artifact is a single self-contained HTML file with:

- **Header**: repo name, file count, language breakdown, dominant framework
- **Architecture body**: long-form narrative with `[file/path.py:42]` citations
- **Dependency Graph**: D3 force-directed module map, ~30-80 nodes, colored by role
- **Mermaid Diagrams**: 1-3 sequence diagrams for traced request flows
- **Concept Matrix**: domain concepts × files heatmap
- **Files Panel**: searchable list with extracted symbols and intent summary

## 📦 Project Layout

```
codemap/
├── codemap/
│   ├── agents/         # 7 agent modules
│   ├── sources/        # repo loaders (local, github)
│   ├── renderer/       # HTML compiler + templates
│   ├── client.py       # MiMo OpenAI-compat client
│   ├── pipeline.py     # orchestrator
│   ├── cli.py          # CLI entrypoint
│   └── server.py       # FastAPI app
├── examples/           # sample artifact HTML files
├── tests/
└── README.md
```

## 🛡️ License

MIT
