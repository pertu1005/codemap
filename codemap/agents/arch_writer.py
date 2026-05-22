"""Agent 6: Architecture Writer — author the long-form architecture writeup.

Synthesizes everything (index, per-file extracts, graph, flows, concepts)
into a flowing markdown article a senior engineer would hand to a new
teammate as onboarding.
"""

from codemap.client import MiMoClient
from codemap.lang import lang_instruction


SYSTEM = """You are a senior engineer writing the architecture writeup for a codebase.

You will be given:
- Topic + frameworks + architecture style
- A list of files, each with intent + role + symbols
- A dependency graph (nodes + edges)
- 1-3 traced execution flows (with Mermaid sequence diagrams)
- Named domain concepts grouping files

Write a flowing, engaging architecture document a senior engineer would hand
to a new teammate. Rules:

- Open with a 1-paragraph hook framing what this codebase actually does
- Major sections (use ## headers): Overview, Architecture, Domain Concepts,
  Key Flows, Data & Side Effects, How to Extend
- Cite specific files inline as `[path/to/file.py]` — these become clickable
  in the rendered HTML. Cite the file once when introducing it.
- When discussing flows, reference the diagram by its title in italics.
- Be concrete, not generic. Avoid "this codebase has features".
- End with a short "Where to Start" section pointing to anchor files.
- Length target: about 1500-3500 words depending on max_tokens.

Output the article as Markdown ONLY. No front-matter, just the body.
"""


class ArchWriter:
    """Renders the long-form architecture article."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        topic: str,
        frameworks: list[str],
        architecture_style: str,
        per_file: list[dict],
        graph: dict,
        flows: list[dict],
        concepts: list[dict],
        anchor_files: list[str],
        max_tokens: int = 3500,
        lang: str = "en",
    ) -> dict:
        files_block = "\n".join(
            f"- {p['path']} ({p.get('role','')}): {p.get('intent','').strip()[:200]}"
            for p in per_file
        )
        edge_block = "\n".join(
            f"- {e['source']} → {e['target']} [{e.get('kind','')}]"
            for e in (graph.get("edges") or [])[:60]
        )
        flow_block = "\n".join(
            f"- *{f['title']}*: {f['description']} (trigger: {f['trigger']})"
            for f in flows
        )
        concept_block = "\n".join(
            f"- {c['name']} ({c['importance']}): {c['description']} → {', '.join(c['files'][:5])}"
            for c in concepts
        )

        user = (
            f"Topic: {topic}\n"
            f"Frameworks: {', '.join(frameworks) or 'unknown'}\n"
            f"Architecture style: {architecture_style}\n"
            f"Anchor files: {', '.join(anchor_files)}\n\n"
            f"Files:\n{files_block}\n\n"
            f"Dependency edges:\n{edge_block}\n\n"
            f"Traced flows:\n{flow_block}\n\n"
            f"Concepts:\n{concept_block}\n\n"
            f"Write the architecture writeup."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.45,
            max_tokens=max_tokens,
        )

        return {
            "article_md": resp.get("content") or "",
            "tokens": resp.get("tokens", {}).get("total", 0),
            "error": resp.get("error"),
        }
