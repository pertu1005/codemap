"""HTML compiler — assemble the standalone CodeMap artifact."""

import json
import html as html_lib
import re
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape


TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


# Match `path/to/file.py` or `[path/to/file.py:42]` style citations
CITATION_RE = re.compile(r"\[([\w\-./_]+\.\w+)(?::(\d+))?\]")


def _md_to_html(md: str, valid_paths: set[str] | None = None) -> str:
    """Minimal markdown → HTML.

    Supports headers, bold, italic, code, lists, paragraphs, and `[file.py]`
    citations that are turned into anchor links to the files panel when the
    path appears in `valid_paths`.
    """
    if not md:
        return ""
    lines = md.split("\n")
    out: list[str] = []
    in_list = False
    in_code = False
    code_buf: list[str] = []

    def flush_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    def linkify_citations(text: str) -> str:
        def repl(m):
            path = m.group(1)
            line = m.group(2)
            slug = "file-" + re.sub(r"[^a-zA-Z0-9]+", "-", path).strip("-")
            label = path + (f":{line}" if line else "")
            if valid_paths and path in valid_paths:
                return f'<a class="cite" href="#{slug}" data-path="{html_lib.escape(path)}">{html_lib.escape(label)}</a>'
            return f'<code class="cite-missing">{html_lib.escape(label)}</code>'
        return CITATION_RE.sub(repl, text)

    def inline(text: str) -> str:
        text = html_lib.escape(text)
        # Re-allow our own citation anchor markers (escaped above as &#x5B;...&#x5D;)
        text = text.replace("&#x5B;", "[").replace("&#x5D;", "]")
        text = linkify_citations(text)
        # Bold / italic / inline code (apply AFTER citations so escapes are stable)
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
        return text

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                out.append(
                    "<pre><code>" + html_lib.escape("\n".join(code_buf)) + "</code></pre>"
                )
                code_buf = []
                in_code = False
            else:
                flush_list()
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue
        if line.startswith("### "):
            flush_list()
            out.append(f"<h3>{inline(line[4:])}</h3>")
            continue
        if line.startswith("## "):
            flush_list()
            out.append(f"<h2>{inline(line[3:])}</h2>")
            continue
        if line.startswith("# "):
            flush_list()
            out.append(f"<h1>{inline(line[2:])}</h1>")
            continue
        if line.startswith("- ") or line.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
            continue
        if not line.strip():
            flush_list()
            out.append("")
            continue
        flush_list()
        out.append(f"<p>{inline(line)}</p>")

    flush_list()
    if in_code and code_buf:
        out.append("<pre><code>" + html_lib.escape("\n".join(code_buf)) + "</code></pre>")
    return "\n".join(out)


def render_artifact(result: dict) -> str:
    """Render the final standalone HTML artifact from pipeline output."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("artifact.html.j2")

    files: list[dict] = result.get("files", []) or []
    valid_paths = {f["path"] for f in files}
    article_html = _md_to_html(result.get("article_md", ""), valid_paths=valid_paths)

    # Color groups for the dependency graph: assign each role a stable group id
    role_groups = {}
    for n in result.get("graph", {}).get("nodes", []):
        role = n.get("role") or "domain"
        if role not in role_groups:
            role_groups[role] = len(role_groups) + 1
        n["group"] = role_groups[role]

    return template.render(
        title=result.get("topic", "Codebase") or "Codebase",
        target=result.get("target", "") or "",
        topic=result.get("topic", "") or "",
        summary=result.get("summary", "") or "",
        frameworks=result.get("frameworks", []) or [],
        architecture_style=result.get("architecture_style", "") or "",
        anchor_files=result.get("anchor_files", []) or [],
        repo_summary=result.get("repo_summary", {}) or {},
        files=files,
        graph_json=json.dumps(result.get("graph", {"nodes": [], "edges": []})),
        flows=result.get("flows", []) or [],
        concepts=result.get("concepts", []) or [],
        article_html=article_html,
        run_id=result.get("run_id", ""),
        depth=result.get("depth", "standard"),
        total_tokens=result.get("total_tokens", 0),
        elapsed_seconds=result.get("elapsed_seconds", 0),
        generated_at=datetime.now(timezone.utc).isoformat(),
        role_groups=role_groups,
    )
