"""Agent 1: Indexer — classify the repository at high level.

Given the file metadata produced by the source loader, the indexer asks the
model to identify dominant frameworks, the likely architecture style, and a
short topic label. This becomes the framing context for all downstream agents.
"""

import json
import re
from typing import Optional

from codemap.client import MiMoClient
from codemap.lang import lang_instruction


SYSTEM = """You are a senior code-archeology agent.

You receive a list of file paths from a repository, plus their language and
heuristic role classification. Identify:

- The dominant frameworks/libraries (e.g. FastAPI, React, Express, Django)
- The likely architecture style (e.g. layered, hex/clean, MVC, microservices)
- A short topic label (3-7 words) describing what the project does
- Up to 8 "anchor files" — the files a senior engineer would read FIRST to
  understand this repo. Pick entrypoints, main routers, core domain modules.

Output STRICT JSON only:
{
  "topic": "...",
  "frameworks": ["FastAPI", "Pydantic"],
  "architecture_style": "layered | hex | mvc | microservices | monolith | unknown",
  "anchor_files": ["path/one.py", "path/two.py"],
  "summary": "1-2 sentence framing of what this codebase does"
}
"""


def _parse_json(text: str) -> dict:
    """Lenient JSON parser — strips code fences and surrounding prose."""
    if not text:
        return {}
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    # Try to find a JSON object inside arbitrary prose
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return {}
    return {}


class Indexer:
    """Classifies the repository and selects anchor files."""

    def __init__(self, client: MiMoClient):
        self.client = client

    async def run(
        self,
        files: list[dict],
        repo_summary_dict: dict,
        lang: str = "en",
    ) -> dict:
        # Build a compact file listing the model can read in one prompt
        listing_lines = []
        for f in files[:120]:  # cap to keep prompt size sane
            listing_lines.append(
                f"- {f['path']} [{f['language']}/{f['role']}/{f['size']}B]"
            )
        listing = "\n".join(listing_lines)

        user = (
            f"Repository summary: {json.dumps(repo_summary_dict, ensure_ascii=False)}\n\n"
            f"Files:\n{listing}\n\n"
            f"Return JSON only."
        )

        resp = await self.client.chat(
            messages=[{"role": "user", "content": user}],
            system=SYSTEM + lang_instruction(lang),
            temperature=0.3,
            max_tokens=1500,
        )
        tokens = resp.get("tokens", {}).get("total", 0)
        parsed = _parse_json(resp.get("content", "") or "")

        # Sane fallbacks if the model returned nothing
        if not parsed:
            parsed = {
                "topic": "Codebase",
                "frameworks": [],
                "architecture_style": "unknown",
                "anchor_files": [f["path"] for f in files[:5]],
                "summary": "",
            }

        # Validate anchor_files actually exist in the file list
        valid_paths = {f["path"] for f in files}
        anchors: list[str] = parsed.get("anchor_files") or []
        anchors = [a for a in anchors if a in valid_paths]
        if not anchors:
            # Fall back to top-N largest code files
            code_files = [f for f in files if f["kind"] == "code"]
            anchors = [f["path"] for f in code_files[:5]]
        parsed["anchor_files"] = anchors[:8]

        return {
            "topic": parsed.get("topic") or "Codebase",
            "frameworks": parsed.get("frameworks") or [],
            "architecture_style": parsed.get("architecture_style") or "unknown",
            "anchor_files": parsed["anchor_files"],
            "summary": parsed.get("summary") or "",
            "tokens": tokens,
            "raw": resp.get("content", ""),
            "error": resp.get("error"),
        }
