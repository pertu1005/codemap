"""Pipeline orchestrator — runs all 7 CodeMap agents end-to-end.

The 7 stages:
  1. Indexer       — classify the repo (frameworks, architecture style, anchors)
  2. Reader × N    — read each file in parallel, extract symbols + intent
  3. DepMapper     — build cross-file import/call graph
  4. FlowTracer    — trace 1-3 end-to-end request flows as sequence diagrams
  5. ConceptExt    — name domain concepts spanning multiple files
  6. ArchWriter    — write the long-form architecture writeup
  7. Compiler      — render the standalone HTML artifact (handled by renderer)
"""

import asyncio
import time
import uuid
from pathlib import Path

from codemap.client import MiMoClient
from codemap.tracker import TokenTracker
from codemap.config import DEPTH_PRESETS
from codemap.agents.indexer import Indexer
from codemap.agents.reader import Reader
from codemap.agents.dependency_mapper import DependencyMapper
from codemap.agents.flow_tracer import FlowTracer
from codemap.agents.concept_extractor import ConceptExtractor
from codemap.agents.arch_writer import ArchWriter
from codemap.sources.local import walk_repo, repo_summary
from codemap.sources.github import is_github_url, clone_to_tmp, cleanup as gh_cleanup


class Pipeline:
    """Orchestrates the 7-agent codebase analysis pipeline."""

    def __init__(self, client: MiMoClient, tracker: TokenTracker):
        self.client = client
        self.tracker = tracker
        self.indexer = Indexer(client)
        self.reader = Reader(client)
        self.dep_mapper = DependencyMapper(client)
        self.flow_tracer = FlowTracer(client)
        self.concept_extractor = ConceptExtractor(client)
        self.arch_writer = ArchWriter(client)

    def _record(self, run_id: str, agent: str, tokens: int):
        self.tracker.record(tokens, agent=agent, run_id=run_id)

    async def run(
        self,
        target: str,
        depth: str = "standard",
        progress_cb=None,
        lang: str = "auto",
    ) -> dict:
        """Run the full pipeline against a local path or GitHub URL.

        Returns a dict with all stage outputs + final artifact data.
        """
        run_id = str(uuid.uuid4())[:8]
        start = time.time()
        preset = DEPTH_PRESETS.get(depth, DEPTH_PRESETS["standard"])
        max_files = preset["max_files"]
        chunk_lines = preset["chunk_lines"]
        flow_traces = preset["flow_traces"]
        writer_max = preset["writer_max_tokens"]
        concept_enabled = preset["concept_extractor_enabled"]

        # Resolve language
        if lang == "auto":
            from codemap.lang import detect_lang
            lang = detect_lang(target)

        def emit(stage, **kw):
            if progress_cb:
                try:
                    progress_cb(stage, **kw)
                except Exception:
                    pass

        # ── Stage 0: Resolve target → local path ──
        emit("load", status="start", target=target)
        cleanup_path: Path | None = None
        try:
            if is_github_url(target):
                root = clone_to_tmp(target)
                cleanup_path = root
                target_label = target
            else:
                root = Path(target).expanduser().resolve()
                target_label = str(root)
                if not root.exists() or not root.is_dir():
                    return {"error": f"Target is not a directory: {target}"}

            files = walk_repo(root, max_files=max_files)
            summary = repo_summary(files)
            emit("load", status="done", file_count=len(files))

            if not files:
                return {"error": "No analyzable files found in target."}

            # ── Stage 1: Index ──
            emit("index", status="start")
            index = await self.indexer.run(files, summary, lang=lang)
            self._record(run_id, "indexer", index["tokens"])
            topic = index["topic"]
            emit("index", status="done",
                 frameworks=len(index["frameworks"]),
                 anchors=len(index["anchor_files"]))

            # ── Stage 2: Read (parallel, capped concurrency) ──
            emit("read", status="start", count=len(files))
            sem = asyncio.Semaphore(8)

            async def _read_one(meta):
                async with sem:
                    return await self.reader.run(
                        meta, chunk_lines=chunk_lines, lang=lang,
                    )

            read_tasks = [_read_one(f) for f in files]
            read_results = await asyncio.gather(*read_tasks, return_exceptions=True)
            per_file: list[dict] = []
            for i, r in enumerate(read_results):
                if isinstance(r, Exception):
                    continue
                self._record(run_id, "reader", r.get("tokens", 0))
                per_file.append(r)
            emit("read", status="done", files=len(per_file))

            # ── Stage 3: Dependency graph ──
            emit("graph", status="start")
            graph = await self.dep_mapper.run(per_file, lang=lang)
            self._record(run_id, "dep_mapper", graph.get("tokens", 0))
            emit("graph", status="done",
                 nodes=len(graph.get("nodes", [])),
                 edges=len(graph.get("edges", [])))

            # ── Stage 4: Flow tracer + Stage 5: Concept extractor (parallel) ──
            emit("flow", status="start")
            if concept_enabled:
                emit("concepts", status="start")
                flow_task = self.flow_tracer.run(
                    graph, per_file, max_flows=flow_traces, lang=lang,
                )
                concept_task = self.concept_extractor.run(
                    per_file, topic=topic, lang=lang,
                )
                flows_res, concepts_res = await asyncio.gather(
                    flow_task, concept_task,
                )
                self._record(run_id, "concept_extractor",
                             concepts_res.get("tokens", 0))
                emit("concepts", status="done",
                     count=len(concepts_res.get("concepts", [])))
            else:
                flows_res = await self.flow_tracer.run(
                    graph, per_file, max_flows=flow_traces, lang=lang,
                )
                concepts_res = {"concepts": [], "tokens": 0}
            self._record(run_id, "flow_tracer", flows_res.get("tokens", 0))
            emit("flow", status="done", count=len(flows_res.get("flows", [])))

            # ── Stage 6: Architecture writeup ──
            emit("write", status="start")
            article = await self.arch_writer.run(
                topic=topic,
                frameworks=index["frameworks"],
                architecture_style=index["architecture_style"],
                per_file=per_file,
                graph=graph,
                flows=flows_res.get("flows", []),
                concepts=concepts_res.get("concepts", []),
                anchor_files=index["anchor_files"],
                max_tokens=writer_max,
                lang=lang,
            )
            self._record(run_id, "arch_writer", article.get("tokens", 0))
            emit("write", status="done", chars=len(article.get("article_md", "")))

            elapsed = time.time() - start
            total_tokens = sum([
                index.get("tokens", 0),
                sum(p.get("tokens", 0) for p in per_file),
                graph.get("tokens", 0),
                flows_res.get("tokens", 0),
                concepts_res.get("tokens", 0),
                article.get("tokens", 0),
            ])

            return {
                "run_id": run_id,
                "target": target_label,
                "topic": topic,
                "depth": depth,
                "lang": lang,
                "summary": index.get("summary", ""),
                "frameworks": index["frameworks"],
                "architecture_style": index["architecture_style"],
                "anchor_files": index["anchor_files"],
                "repo_summary": summary,
                "files": per_file,
                "graph": graph,
                "flows": flows_res.get("flows", []),
                "concepts": concepts_res.get("concepts", []),
                "article_md": article.get("article_md", ""),
                "total_tokens": total_tokens,
                "elapsed_seconds": round(elapsed, 2),
                "errors": [
                    e for e in [
                        index.get("error"),
                        graph.get("error"),
                        flows_res.get("error"),
                        concepts_res.get("error"),
                        article.get("error"),
                    ] if e
                ],
            }
        finally:
            if cleanup_path:
                gh_cleanup(cleanup_path)
