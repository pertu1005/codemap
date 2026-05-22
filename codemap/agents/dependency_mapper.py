"""Agent 3: Dependency Mapper — build the cross-file dependency graph.

Reads the per-file extraction output and produces a structured graph:
nodes (one per file) and edges (imports / outgoing calls between files).
"""

from codemap.client import MiMoClient
from codemap.agents.indexer import _parse_json
from codemap.lang import lang_instruction


SYSTEM = """You build a dependency graph from per-file extracted facts.

You receive a list of files with their imports and outgoing calls. Produce a
graph where each node is a file and each edge represents a dependency
(import-of OR call-into). Resolve module/import strings to concrete file paths
when the path can be inferred from the listing.

Output STRICT JSON:
{
  "nodes": [
    {"id": "path/file.py", "label": "file.py", "role": "domain|interface|...", "language": "python", "weight": 1}
  ],
  "edges": [
    {"source": "path/a.py", "target": "path/b.py", "kind": "import|call", "weight": 1}
  ]
}

Rules:
- Only include edges where BOTH source and target appear in the input file list
- Skip stdlib / external package edges
- Drop self-loops
- Cap weight at 5 (multiple references between same pair = higher weight)
- Trim labels to filename basename for readability
"""


class DependencyMapper:
    """Synthesizes the file-level dependency graph."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        per_file: list[dict],
        lang: str = "en",
    ) -> dict:
        # Compact representation — just enough to ground the model
        listing_lines = []
        for f in per_file:
            imports = ", ".join(f.get("imports", [])[:8])
            calls = ", ".join(f.get("outgoing_calls", [])[:8])
            listing_lines.append(
                f"- {f['path']} ({f.get('language','')}/{f.get('role','')})"
                f"\n    imports: {imports}"
                f"\n    calls: {calls}"
            )
        listing = "\n".join(listing_lines)

        user = (
            f"Files:\n{listing}\n\n"
            f"Build the dependency graph. Return JSON only."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.2,
            max_tokens=4000,
        )
        tokens = resp.get("tokens", {}).get("total", 0)
        parsed = _parse_json(resp.get("content", "") or "")

        valid_paths = {f["path"] for f in per_file}
        nodes_in: list[dict] = parsed.get("nodes") or []
        edges_in: list[dict] = parsed.get("edges") or []

        # Always include every analyzed file as a node, even if model omitted it
        node_ids: dict[str, dict] = {}
        for f in per_file:
            node_ids[f["path"]] = {
                "id": f["path"],
                "label": f["path"].split("/")[-1],
                "role": f.get("role", ""),
                "language": f.get("language", ""),
                "weight": 1,
            }
        for n in nodes_in:
            nid = n.get("id")
            if nid in valid_paths:
                node_ids[nid].update({
                    k: v for k, v in n.items()
                    if k in ("label", "role", "language", "weight") and v
                })

        # Filter edges to known nodes, dedupe + accumulate weights
        edge_map: dict[tuple[str, str, str], int] = {}
        for e in edges_in:
            s = e.get("source")
            t = e.get("target")
            k = (e.get("kind") or "import").lower()
            if k not in ("import", "call"):
                k = "import"
            if not s or not t or s == t:
                continue
            if s not in valid_paths or t not in valid_paths:
                continue
            w = e.get("weight") or 1
            key = (s, t, k)
            edge_map[key] = min(5, edge_map.get(key, 0) + w)

        return {
            "nodes": list(node_ids.values()),
            "edges": [
                {"source": s, "target": t, "kind": k, "weight": w}
                for (s, t, k), w in edge_map.items()
            ],
            "tokens": tokens,
            "error": resp.get("error"),
        }
