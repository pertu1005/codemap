"""Agent 2: Reader — read a single file and extract structured intent + symbols.

Each file is read independently in parallel, so this agent is the per-file
worker. It pulls intent, public symbols, imports, and outgoing references.
"""

from codemap.client import MiMoClient
from codemap.agents.indexer import _parse_json
from codemap.lang import lang_instruction
from codemap.sources.local import read_file_capped


SYSTEM = """You read a single source file and extract structural facts.

Return STRICT JSON:
{
  "intent": "1-2 sentence summary of what this file does",
  "symbols": [
    {"name": "ClassOrFunc", "kind": "class|function|constant|var", "summary": "..."}
  ],
  "imports": ["module.or.package", "./other-file"],
  "outgoing_calls": ["ClassOrFunc", "module.func"],
  "side_effects": ["http", "db", "filesystem", "subprocess", "global_state"],
  "complexity": "low|medium|high"
}

Rules:
- Cap at 10 most important symbols (skip private helpers)
- imports = strings as written in import/require/use statements
- outgoing_calls = names of functions/classes referenced from OTHER files
  (skip stdlib + builtins)
- side_effects = empty list if pure
"""


class Reader:
    """Reads one file and extracts structured intent + symbols."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        file_meta: dict,
        chunk_lines: int = 350,
        lang: str = "en",
    ) -> dict:
        content = read_file_capped(file_meta["abs_path"], max_lines=chunk_lines)
        path = file_meta["path"]
        language = file_meta.get("language", "")

        user = (
            f"File: {path}\n"
            f"Language: {language}\n"
            f"Role: {file_meta.get('role','')}\n"
            f"---\n{content}\n---\n"
            f"Return JSON only."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.2,
            max_tokens=1200,
        )
        tokens = resp.get("tokens", {}).get("total", 0)
        parsed = _parse_json(resp.get("content", "") or "")

        return {
            "path": path,
            "language": language,
            "role": file_meta.get("role", ""),
            "intent": parsed.get("intent") or "",
            "symbols": parsed.get("symbols") or [],
            "imports": parsed.get("imports") or [],
            "outgoing_calls": parsed.get("outgoing_calls") or [],
            "side_effects": parsed.get("side_effects") or [],
            "complexity": parsed.get("complexity") or "low",
            "tokens": tokens,
            "error": resp.get("error"),
        }
