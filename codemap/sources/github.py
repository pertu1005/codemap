"""GitHub repo loader — clone a public repo to a temp dir and walk it."""

from __future__ import annotations
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse


GH_URL_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


def is_github_url(target: str) -> bool:
    """Detect whether a target string looks like a GitHub URL."""
    if not target:
        return False
    if target.startswith("git@github.com:"):
        return True
    return bool(GH_URL_RE.match(target.strip()))


def parse_github(target: str) -> tuple[str, str]:
    """Return (owner, repo) parsed from a GitHub URL."""
    target = target.strip()
    if target.startswith("git@github.com:"):
        rest = target.split(":", 1)[1]
        owner, repo = rest.rstrip("/").split("/", 1)
        return owner, repo.removesuffix(".git")
    m = GH_URL_RE.match(target)
    if not m:
        raise ValueError(f"Not a GitHub URL: {target}")
    return m.group("owner"), m.group("repo").removesuffix(".git")


def clone_to_tmp(target: str, depth: int = 1) -> Path:
    """Shallow-clone a public GitHub repo to a temp dir. Returns the clone path."""
    owner, repo = parse_github(target)
    tmp_root = Path(tempfile.mkdtemp(prefix=f"codemap_{owner}_{repo}_"))
    clone_url = f"https://github.com/{owner}/{repo}.git"
    try:
        subprocess.run(
            ["git", "clone", "--depth", str(depth), clone_url, str(tmp_root)],
            check=True,
            capture_output=True,
            timeout=180,
        )
    except subprocess.CalledProcessError as e:
        shutil.rmtree(tmp_root, ignore_errors=True)
        raise RuntimeError(
            f"git clone failed for {clone_url}: {e.stderr.decode('utf-8', errors='replace')[:300]}"
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(tmp_root, ignore_errors=True)
        raise RuntimeError(f"git clone timed out for {clone_url}")
    return tmp_root


def cleanup(path: Path):
    """Remove a previously-cloned temp dir."""
    if path and path.exists():
        shutil.rmtree(path, ignore_errors=True)
