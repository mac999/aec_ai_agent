"""Run the sibling projects as subprocesses without touching their folders.

Both tools take an external config with absolute paths, so every file they
write lands in this project. Bytecode caching is off for the same reason.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from ..config import Config

log = logging.getLogger("aec")


def _run(cmd: list[str], cwd: Path, logfile: Path, env: dict | None = None) -> None:
    logfile.parent.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    full = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", **(env or {})}
    with open(logfile, "w", encoding="utf-8") as f:
        code = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, env=full).returncode
    if code:
        tail = "\n".join(logfile.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
        raise RuntimeError(f"{Path(cmd[1]).name} exited with {code}; see {logfile}\n{tail}")


class GeneratorTool:
    """gen_aec_syn_data: documents in, training and retrieval JSONL out."""

    def __init__(self, cfg: Config):
        self.repo, self.s = cfg.path("gen_tool"), cfg["synthesis"]
        self.docs, self.out = cfg.path("docs"), cfg.path("output") / "synthetic"

    def config(self) -> dict:
        s, base = self.s, json.loads((self.repo / "config.json").read_text(encoding="utf-8"))
        return {**base, "input_dir": str(self.docs), "output_dir": str(self.out / "data"),
                "dataset_mode": s["datasets"], "llm_backend": s["backend"],
                "ollama_model": s["model"], "ollama_base_url": s["ollama_url"],
                "llm_parallel": s["parallel"], "qa_per_chunk": s["qa_per_chunk"],
                "max_samples_per_doc": s["max_samples_per_doc"],
                "doc_routing": "both", "corpus_routes": []}

    def generate(self, docs: list[Path] | None = None) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        path = self.out / "config.json"
        path.write_text(json.dumps(self.config(), ensure_ascii=False, indent=1), encoding="utf-8")
        cmd = [sys.executable, str(self.repo / "main.py"), "--config", str(path), "--only-new"]
        for d in docs or []:
            cmd += ["--hwpx" if d.suffix == ".hwpx" else "--pdf", str(d)]
        _run(cmd, self.out, self.out / "generate.log")

    def read_hwpx(self, path: Path) -> list[str]:
        """Text blocks, read with the generator's own extractor so both sides agree."""
        spec = importlib.util.spec_from_file_location("_gen_hwpx", self.repo / "src" / "hwpx_extractor.py")
        mod, keep = importlib.util.module_from_spec(spec), sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        sys.modules[spec.name] = mod               # dataclasses look their module up here
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = keep
            sys.modules.pop(spec.name, None)
        return [b for _, text in mod.read_hwpx(path) for b in text.split("\n\n") if b.strip()]


class KcbenchTool:
    """kcbench: mines graded items from generated data and splits off the holdout."""

    def __init__(self, cfg: Config):
        self.repo = cfg.path("kcbench") / "benchmark"
        self.out = cfg.path("output") / "benchmark"
        self.cfg = {"extends": str(self.repo / "config_kr_v054.json"),
                    "corpus_dir": str(cfg.path("docs")), "metadata_dir": str(cfg.path("docs")),
                    "generated_dir": str(cfg.path("output") / "synthetic" / "data"),
                    "pipeline_dir": str(cfg.path("gen_tool")), "out_dir": str(self.out / "kcbench"),
                    **cfg.at("benchmark.kcbench", {})}

    def __call__(self, command: str, *args: str) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        path = self.out / "kcbench_config.json"
        path.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        if command == "holdout":          # it also writes a copy, by default into its own repository
            args = (*args, "--mirror", str(self.out / "holdout_mirror.json"))
        before = self._listing()
        _run([sys.executable, str(self.repo / "cb.py"), command, "-c", str(path), *args],
             self.out, self.out / "logs" / f"{command}.log")
        if added := self._listing() - before:
            raise RuntimeError(f"kcbench {command} wrote into its own repository: {sorted(added)}")

    def _listing(self) -> set[str]:
        """Files at the top of the repository and beside its code, where stray output would land."""
        top = self.repo.parent
        return {str(p) for d in (top, self.repo, self.repo / "kcbench") for p in d.iterdir() if p.is_file()}
