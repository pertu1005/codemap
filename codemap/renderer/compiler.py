"""Compatibility shim — re-exports the compiler so `from codemap.renderer.compiler import render_artifact` works."""

from codemap.renderer import render_artifact, _md_to_html  # noqa: F401
