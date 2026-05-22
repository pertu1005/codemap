"""Agent 4: Flow Tracer — produce 1-3 end-to-end request flow diagrams.

Given a dependency graph and per-file extracts, picks the most important
"happy path" flows (e.g. HTTP request → handler → service → DB) and produces
Mermaid sequence diagrams for each.
"""

from codemap.client import MiMoClient
from codemap.agents.indexer import _parse_json
from codemap.lang import lang_instruction


SYSTEM = """You trace end-to-end execution flows in a codebase.

Given a dependency graph and per-file intent summaries, identify 1-3
"high-value" request lifecycles a senior engineer would want to understand
first (e.g. an HTTP request from router → handler → service → DB, or a
background job kicked from CLI through worker pool).

For each flow, produce a Mermaid sequence diagram describing the call order.

Output STRICT JSON:
{
  "flows": [
    {
      "title": "Short title (5-8 words)",
      "description": "1-sentence summary of what triggers this flow",
      "trigger": "HTTP POST /foo | CLI command | scheduled job | ...",
      "mermaid": "sequenceDiagram\\n  Client->>Router: POST /foo\\n  Router->>Service: handle()\\n  ..."
    }
  ]
}

Mermaid rules:
- Use sequenceDiagram only
- Keep each diagram under 12 actors
- Actors should be filename-based labels (Router, Service, etc.)
- Escape newlines as \\n in JSON
"""


class FlowTracer:
    """Picks important flows and renders Mermaid sequence diagrams for them."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        graph: dict,
        per_file: list[dict],
        max_flows: int = 2,
        lang: str = "en",
    ) -> dict:
        # Build compact context: per-file intent + graph edge summary
        intent_block = "\n".join(
            f"- {p['path']}: {p.get('intent','').strip()[:140]}"
            for p in per_file[:60]
            if p.get("intent")
        )
        edges = graph.get("edges", []) or []
        edge_block = "\n".join(
            f"- {e['source']} → {e['target']} [{e.get('kind','import')}]"
            for e in edges[:80]
        )

        user = (
            f"Per-file intent:\n{intent_block}\n\n"
            f"Edges:\n{edge_block}\n\n"
            f"Pick at most {max_flows} flows. Return JSON only."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.4,
            max_tokens=2500,
        )
        tokens = resp.get("tokens", {}).get("total", 0)
        parsed = _parse_json(resp.get("content", "") or "")

        flows = parsed.get("flows") or []
        clean: list[dict] = []
        for f in flows[:max_flows]:
            mermaid = f.get("mermaid") or ""
            if not mermaid.strip():
                continue
            clean.append({
                "title": f.get("title") or "Flow",
                "description": f.get("description") or "",
                "trigger": f.get("trigger") or "",
                "mermaid": mermaid,
            })

        return {
            "flows": clean,
            "tokens": tokens,
            "error": resp.get("error"),
        }
