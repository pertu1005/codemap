"""Smoke test — verify all modules import + compiler runs end-to-end on synthetic data."""

from datetime import datetime, timezone


def test_imports():
    """All modules should import without errors."""
    import codemap
    import codemap.client
    import codemap.config
    import codemap.tracker
    import codemap.pipeline
    import codemap.cli
    import codemap.server
    import codemap.lang
    import codemap.agents.indexer
    import codemap.agents.reader
    import codemap.agents.dependency_mapper
    import codemap.agents.flow_tracer
    import codemap.agents.concept_extractor
    import codemap.agents.arch_writer
    import codemap.sources.local
    import codemap.sources.github
    import codemap.renderer
    import codemap.renderer.compiler
    assert codemap.__version__ == "0.1.0"


def test_indexer_json_parse():
    """JSON parser should handle code-fenced and bare JSON."""
    from codemap.agents.indexer import _parse_json
    assert _parse_json('{"a": 1}') == {"a": 1}
    assert _parse_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert _parse_json('Some preamble\n{"a": 3}\nTrailing text') == {"a": 3}
    assert _parse_json("garbage") == {}


def test_lang_detect():
    from codemap.lang import detect_lang
    assert detect_lang("How does this work?") == "en"
    assert detect_lang("Bagaimana cara kerja sistem ini?") == "id"
    assert detect_lang("gua mau bikin bot lu garap") == "id"


def test_github_url_parse():
    from codemap.sources.github import is_github_url, parse_github
    assert is_github_url("https://github.com/foo/bar")
    assert is_github_url("https://github.com/foo/bar.git")
    assert not is_github_url("https://gitlab.com/foo/bar")
    assert parse_github("https://github.com/foo/bar.git") == ("foo", "bar")


def test_local_walk(tmp_path):
    from codemap.sources.local import walk_repo, repo_summary
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def main():\n    pass\n")
    (tmp_path / "src" / "util.py").write_text("X = 1\n")
    (tmp_path / "README.md").write_text("# Sample")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("// junk")
    files = walk_repo(tmp_path, max_files=20)
    paths = {f["path"] for f in files}
    assert "src/app.py" in paths
    assert "src/util.py" in paths
    assert "README.md" in paths
    # node_modules should be pruned
    assert not any("node_modules" in p for p in paths)
    summ = repo_summary(files)
    assert summ["file_count"] == len(files)
    assert "python" in summ["by_language"]


def test_compiler_renders():
    """Compiler should produce a self-contained HTML page from synthetic data."""
    from codemap.renderer import render_artifact

    fake = {
        "run_id": "test1234",
        "target": "/fake/repo",
        "topic": "Sample multi-agent pipeline",
        "depth": "standard",
        "summary": "A test codebase for the smoke test.",
        "frameworks": ["FastAPI", "Pydantic"],
        "architecture_style": "layered",
        "anchor_files": ["app.py", "core.py"],
        "repo_summary": {
            "file_count": 3,
            "total_size": 4321,
            "by_language": {"python": 3},
            "by_role": {"domain": 2, "interface": 1},
        },
        "files": [
            {
                "path": "app.py", "language": "python", "role": "interface",
                "intent": "FastAPI entrypoint", "complexity": "low",
                "symbols": [{"name": "create_app", "kind": "function", "summary": "factory"}],
                "imports": ["fastapi"], "outgoing_calls": ["Service.handle"],
                "side_effects": ["http"],
            },
            {
                "path": "core.py", "language": "python", "role": "domain",
                "intent": "Domain service",
                "symbols": [{"name": "Service", "kind": "class", "summary": "core"}],
            },
            {
                "path": "util.py", "language": "python", "role": "util",
                "intent": "Helpers",
                "symbols": [],
            },
        ],
        "graph": {
            "nodes": [
                {"id": "app.py", "label": "app.py", "role": "interface", "language": "python", "weight": 1},
                {"id": "core.py", "label": "core.py", "role": "domain", "language": "python", "weight": 2},
                {"id": "util.py", "label": "util.py", "role": "util", "language": "python", "weight": 1},
            ],
            "edges": [
                {"source": "app.py", "target": "core.py", "kind": "import", "weight": 1},
                {"source": "core.py", "target": "util.py", "kind": "call", "weight": 2},
            ],
        },
        "flows": [
            {
                "title": "POST /items",
                "description": "Create a new item",
                "trigger": "HTTP POST /items",
                "mermaid": "sequenceDiagram\n  Client->>App: POST /items\n  App->>Service: create()\n  Service->>Util: validate()\n",
            }
        ],
        "concepts": [
            {"name": "Item Lifecycle", "description": "Creating and updating items", "files": ["app.py", "core.py"], "importance": "high"},
            {"name": "Helpers", "description": "Common utilities", "files": ["util.py"], "importance": "low"},
        ],
        "article_md": (
            "## Overview\n\n"
            "This codebase is a demo. Read [app.py] first, then [core.py].\n\n"
            "## Architecture\n\n"
            "Layered: interface → domain → util. The [util.py] module holds helpers.\n"
        ),
        "total_tokens": 12345,
        "elapsed_seconds": 4.2,
    }

    html = render_artifact(fake)
    assert "<!DOCTYPE html>" in html
    assert "Sample multi-agent pipeline" in html
    assert "app.py" in html
    assert "POST /items" in html
    assert "Item Lifecycle" in html
    # Citation should be linkified to the file anchor
    assert 'href="#file-app-py"' in html
    # Article should have rendered
    assert "<h2>Architecture</h2>" in html
    # Graph data should be embedded
    assert "graph-data" in html
