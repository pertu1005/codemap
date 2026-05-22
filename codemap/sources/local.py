"""Local repository loader — walk a directory tree, classify files, read content."""

from __future__ import annotations
import fnmatch
import os
from pathlib import Path
from typing import Iterable


# Languages we actually care about for architecture analysis
LANG_BY_EXT = {
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java", ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
    ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".h": "cpp",
    ".c": "c",
    ".swift": "swift",
    ".sol": "solidity",
    ".ex": "elixir", ".exs": "elixir",
    ".scala": "scala",
    ".vue": "vue", ".svelte": "svelte",
    ".sh": "shell", ".bash": "shell",
    ".sql": "sql",
}

CONFIG_PATTERNS = {
    "package.json", "pyproject.toml", "requirements.txt", "Cargo.toml",
    "go.mod", "Gemfile", "Makefile", "Dockerfile", "docker-compose.yml",
    "docker-compose.yaml", ".env.example", "tsconfig.json", "tox.ini",
    "setup.py", "setup.cfg", "build.gradle", "pom.xml", "composer.json",
}

DOC_EXTS = {".md", ".rst", ".adoc", ".txt"}

IGNORE_DIRS = {
    "node_modules", ".git", ".hg", ".svn", "venv", ".venv", "env", ".env",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "build", "dist", "target", ".idea", ".vscode", ".next",
    "coverage", "htmlcov", ".nyc_output", "vendor",
    ".cache", ".turbo", ".parcel-cache", "out",
}

IGNORE_FILES = {
    ".DS_Store", "Thumbs.db",
}


def _classify_role(rel_path: str, language: str | None) -> str:
    """Heuristic: classify what role this file plays in the codebase."""
    p = rel_path.lower()
    if any(seg in p for seg in ("/test/", "/tests/", "test_", "_test.", ".spec.", ".test.")):
        return "test"
    if any(seg in p for seg in ("/migrations/", "/migration/", "alembic", "/schema/")):
        return "schema"
    if any(seg in p for seg in ("/router", "/routes/", "/routes.", "/handler", "/controller", "/api/", "/views.", "/views/")):
        return "interface"
    if any(seg in p for seg in ("/model", "/entity", "/orm", "/db.", "/database")):
        return "data"
    if any(seg in p for seg in ("/service", "/usecase", "/domain/", "/business", "/core/", "/logic/")):
        return "domain"
    if any(seg in p for seg in ("/util", "/helper", "/common/", "/lib/", "/shared/")):
        return "util"
    if any(seg in p for seg in ("/config", "/settings", "/setup")) or rel_path in CONFIG_PATTERNS:
        return "config"
    if any(seg in p for seg in ("/cli", "/command", "/main.", "/entry", "/__main__")):
        return "entrypoint"
    if any(seg in p for seg in ("/agent", "/worker", "/job/", "/task")):
        return "domain"
    if any(seg in p for seg in ("/client", "/sdk", "/adapter", "/integration")):
        return "integration"
    if any(seg in p for seg in ("/component", "/widget", "/page/", "/screen")):
        return "ui"
    if language in ("javascript", "typescript", "vue", "svelte"):
        return "ui"
    return "domain"


def _is_text_file(path: Path, max_bytes: int = 4096) -> bool:
    try:
        with open(path, "rb") as f:
            chunk = f.read(max_bytes)
        if b"\x00" in chunk:
            return False
        return True
    except Exception:
        return False


def walk_repo(
    root: Path,
    max_files: int = 200,
    extra_excludes: Iterable[str] = (),
) -> list[dict]:
    """Walk a repository, return file metadata list."""
    root = root.resolve()
    excludes = set(IGNORE_DIRS) | set(extra_excludes)

    files: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # Prune ignored dirs in-place
        dirnames[:] = [d for d in dirnames if d not in excludes and not d.startswith(".")]
        for name in filenames:
            if name in IGNORE_FILES:
                continue
            full = Path(dirpath) / name
            try:
                rel = str(full.relative_to(root))
            except ValueError:
                continue
            if any(fnmatch.fnmatch(rel, pat) for pat in excludes):
                continue
            ext = full.suffix.lower()
            language = LANG_BY_EXT.get(ext)
            is_doc = ext in DOC_EXTS
            is_config = name in CONFIG_PATTERNS
            if not (language or is_doc or is_config):
                continue
            try:
                size = full.stat().st_size
            except Exception:
                continue
            if size > 500_000:  # skip huge files
                continue
            if not _is_text_file(full):
                continue
            kind = "code" if language else ("config" if is_config else "doc")
            role = _classify_role(rel, language)
            files.append({
                "path": rel,
                "abs_path": str(full),
                "size": size,
                "language": language or ext.lstrip("."),
                "kind": kind,
                "role": role,
            })
            if len(files) >= max_files * 4:
                break
        if len(files) >= max_files * 4:
            break

    # Prioritize: code first, by size descending (bigger files = more architectural weight)
    files.sort(key=lambda f: (
        0 if f["kind"] == "code" else (1 if f["kind"] == "config" else 2),
        -f["size"],
    ))
    return files[:max_files]


def read_file_capped(abs_path: str, max_lines: int = 350) -> str:
    """Read a file capped to max_lines. Returns string with lines joined."""
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
            lines = []
            for i, line in enumerate(f):
                if i >= max_lines:
                    lines.append(f"... (truncated at line {max_lines})")
                    break
                lines.append(line.rstrip("\n"))
            return "\n".join(lines)
    except Exception as e:
        return f"<<read error: {e}>>"


def repo_summary(files: list[dict]) -> dict:
    """Compute aggregate stats for the repo."""
    by_lang: dict[str, int] = {}
    by_role: dict[str, int] = {}
    total_size = 0
    for f in files:
        by_lang[f["language"]] = by_lang.get(f["language"], 0) + 1
        by_role[f["role"]] = by_role.get(f["role"], 0) + 1
        total_size += f["size"]
    return {
        "file_count": len(files),
        "total_size": total_size,
        "by_language": dict(sorted(by_lang.items(), key=lambda x: -x[1])),
        "by_role": dict(sorted(by_role.items(), key=lambda x: -x[1])),
    }
