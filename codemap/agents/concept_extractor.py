"""Agent 5: Concept Extractor — name domain concepts spanning multiple files.

Looks across all per-file extracts and groups symbols/intent into named
domain concepts (e.g. "Authentication", "Order Lifecycle", "Token Tracker").
Each concept points back to the files that implement it.
"""

from codemap.client import MiMoClient
from codemap.agents.indexer import _parse_json
from codemap.lang import lang_instruction


SYSTEM = """You name the domain concepts of a codebase.

Given per-file intent summaries and extracted symbols, identify the cohesive
domain concepts that span MULTIPLE files. A concept is something a domain
expert would name when asked "what does this codebase model?".

For each concept produce:
- name: 1-3 word label
- description: 1-sentence summary
- files: list of file paths that implement this concept (must be in input)
- importance: high|medium|low

Output STRICT JSON:
{
  "concepts": [
    {"name": "Authentication", "description": "...", "files": ["..."], "importance": "high"}
  ]
}

Aim for 4-12 concepts. Skip trivial groupings (e.g. "imports", "tests").
"""


class ConceptExtractor:
    """Identifies cross-file domain concepts."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        per_file: list[dict],
        topic: str = "",
        lang: str = "en",
    ) -> dict:
        intent_lines = []
        for p in per_file:
            symbols = ", ".join(s.get("name", "") for s in p.get("symbols", [])[:5])
            intent_lines.append(
                f"- {p['path']} ({p.get('role','')}): {p.get('intent','').strip()[:160]}"
                + (f" [symbols: {symbols}]" if symbols else "")
            )
        listing = "\n".join(intent_lines)

        user = (
            f"Topic: {topic}\n\n"
            f"Per-file extracts:\n{listing}\n\n"
            f"Return JSON only."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.3,
            max_tokens=2200,
        )
        tokens = resp.get("tokens", {}).get("total", 0)
        parsed = _parse_json(resp.get("content", "") or "")

        valid_paths = {f["path"] for f in per_file}
        concepts_in = parsed.get("concepts") or []
        clean: list[dict] = []
        for c in concepts_in:
            files = [p for p in (c.get("files") or []) if p in valid_paths]
            if not files:
                continue
            clean.append({
                "name": c.get("name") or "Unnamed",
                "description": c.get("description") or "",
                "files": files,
                "importance": c.get("importance") or "medium",
            })

        return {
            "concepts": clean,
            "tokens": tokens,
            "error": resp.get("error"),
        }
