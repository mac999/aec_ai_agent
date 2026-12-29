"""Runs a flow in a process of its own: one at a time, watched through files.

output/flow_runs/<id>/ holds run.json (state of each stage) and log.txt. The run goes on
when the web server restarts, and is found again through its process number.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from ..config import ROOT
from . import FlowError, Flows

WINDOWS = os.name == "nt"


def _win_cmdline(pid: int) -> str:
    """Windows has no /proc: read a running process's command line through the API ("" once it has ended)."""
    import ctypes
    from ctypes import wintypes as w
    k, nt = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
    k.GetExitCodeProcess.argtypes = (w.HANDLE, ctypes.POINTER(w.DWORD))
    k.CloseHandle.argtypes = (w.HANDLE,)
    nt.NtQueryInformationProcess.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG))
    h = k.OpenProcess(0x1000, False, pid)                # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        code, size = w.DWORD(), w.ULONG()
        if not k.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:     # STILL_ACTIVE
            return ""
        nt.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(size))           # ProcessCommandLineInformation
        buf = ctypes.create_string_buffer(size.value or 1)
        if nt.NtQueryInformationProcess(h, 60, buf, size, ctypes.byref(size)) != 0:
            return ""

        class UnicodeString(ctypes.Structure):
            _fields_ = [("Length", w.USHORT), ("MaximumLength", w.USHORT), ("Buffer", ctypes.c_void_p)]
        u = UnicodeString.from_buffer(buf)
        return ctypes.wstring_at(u.Buffer, u.Length // 2) if u.Buffer else ""
    finally:
        k.CloseHandle(h)


def write_state(folder: Path, state: dict) -> None:
    tmp = folder / "run.tmp"
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / "run.json")


class RunRecord:
    """Used inside the run's own process to report how it is getting on."""

    def __init__(self, folder: Path):
        self.folder, self.state = folder, json.loads((folder / "run.json").read_text(encoding="utf-8"))

    def stage(self, name: str, status: str, **info) -> None:
        self.state["stages"][name] = {**self.state["stages"].get(name, {}), "status": status, **info}
        write_state(self.folder, self.state)

    def finish(self, status: str, error: str = "") -> None:
        for x in self.state["stages"].values():
            if x["status"] in ("running", "waiting"):
                x["status"] = "failed" if status == "failed" and x["status"] == "running" else "stopped"
        self.state.update(status=status, error=error, finished=time.time())
        write_state(self.folder, self.state)


def execute(flows: Flows, name: str, only: list[str] | None = None, force: bool = False, folder: Path | None = None) -> None:
    """Run a flow here and now. With `folder`, progress is written there."""
    import logging

    from .. import batch
    from ..pipeline import Pipeline
    record = RunRecord(folder) if folder else None

    def stop(*_):
        batch.stop_started()
        if record:
            record.finish("cancelled")
        os._exit(143)
    signal.signal(signal.SIGTERM, stop)
    if WINDOWS:
        signal.signal(signal.SIGBREAK, stop)             # cancel() sends CTRL_BREAK on Windows
    try:
        flow = flows.load(name)
        if bad := flows.problems(flow):
            raise FlowError(**bad[0])
        if flows.seed(name):
            logging.getLogger("aec").info("%s: started from a copy of the current results", name)
        stages = [s for s in flows.order(flow) if not only or s in only]
        Pipeline(flows.config(name, flow)).run(stages, force, record.stage if record else None)
    except Exception as e:
        if record:
            record.finish("failed", f"{type(e).__name__}: {e}"[:600])
        raise
    if record:
        record.finish("done")


class Runner:
    CHUNK, GRACE = 1 << 16, 10

    def __init__(self, flows: Flows):
        self.flows, self.root, self.lock = flows, flows.cfg.path("output") / "flow_runs", threading.Lock()
        self.keep = flows.cfg.at("flows.keep_runs")

    def _folders(self) -> list[Path]:
        return sorted(p.parent for p in self.root.glob("*/run.json"))

    @staticmethod
    def _read(folder: Path) -> dict:
        """run.json is written by the run alone, so its process number is kept beside it."""
        pid = folder / "pid"
        return {**json.loads((folder / "run.json").read_text(encoding="utf-8")),
                "pid": int(pid.read_text() or 0) if pid.exists() else 0}

    @staticmethod
    def _alive(state: dict) -> bool:
        """A finished child has no command line, and a reused number has another one."""
        if WINDOWS:
            return state["id"] in _win_cmdline(state["pid"])
        try:
            return state["id"] in Path(f"/proc/{state['pid']}/cmdline").read_text()
        except (OSError, KeyError):
            return False

    def latest(self) -> dict | None:
        folders = self._folders()
        if not folders:
            return None
        state = self._read(folders[-1])
        if state["status"] == "running" and not self._alive(state):
            state = self._read(folders[-1])                       # it may just have ended
            if state["status"] == "running" and time.time() - state["started"] > 2:
                record = RunRecord(folders[-1])
                record.finish("failed", "the process ended unexpectedly")
                state = record.state
        return state

    def start(self, name: str, only: list[str] | None = None, force: bool = False) -> dict:
        with self.lock:
            now = self.latest()
            if now and now["status"] == "running":
                raise FlowError("flow.busy", name=now["flow"])
            flow = self.flows.load(name)
            if bad := self.flows.problems(flow):
                raise FlowError(**bad[0])
            stages = [s for s in self.flows.order(flow) if not only or s in only]
            if not stages:
                raise FlowError("flow.empty")
            run = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
            folder = self.root / run
            folder.mkdir(parents=True)
            state = {"id": run, "flow": name, "status": "running", "error": "", "started": time.time(), "finished": None,
                     "stages": {s: {"status": "waiting"} for s in stages}}
            write_state(folder, state)
            came = self.flows.cfg.get("loaded_from") or {}
            cmd = [sys.executable, str(ROOT / "run.py"), *(["--config", came["config"]] if came.get("config") else []),
                   *(["--agent", came["agent"]] if came.get("agent") else []), "--flow", name, "pipeline",
                   "--only", ",".join(stages), *(["--force"] if force else []), "--record", str(folder)]
            with open(folder / "log.txt", "wb") as log:
                proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                        **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS
                                           else {"start_new_session": True}), env={**os.environ, "PYTHONUNBUFFERED": "1"})
            (folder / "pid").write_text(str(proc.pid))
            threading.Thread(target=proc.wait, daemon=True).start()
            for old in self._folders()[:-self.keep]:
                for f in old.iterdir():
                    f.unlink()
                old.rmdir()
            return state

    def cancel(self) -> None:
        state = self.latest()
        if not state or state["status"] != "running" or not self._alive(state):
            raise FlowError("flow.idle")
        if WINDOWS:
            try:
                os.kill(state["pid"], signal.CTRL_BREAK_EVENT)
            except OSError:
                pass
        else:
            os.killpg(state["pid"], signal.SIGTERM)

        def make_sure():
            time.sleep(self.GRACE)
            if self._alive(state):
                if WINDOWS:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(state["pid"])], capture_output=True)
                else:
                    os.killpg(state["pid"], signal.SIGKILL)
        threading.Thread(target=make_sure, daemon=True).start()

    def log(self, run: str, after: int) -> tuple[str, int]:
        """Whole lines written since byte `after`, and where to go on from."""
        path = self.root / run / "log.txt"
        if run not in {p.name for p in self._folders()} or not path.exists():
            return "", 0
        with open(path, "rb") as f:
            f.seek(max(0, after))
            data = f.read(self.CHUNK)
        if len(data) < self.CHUNK:
            data = data[:data.rfind(b"\n") + 1]
        text = data.decode("utf-8", "replace")
        return (text.replace("\r\n", "\n") if WINDOWS else text), max(0, after) + len(data)
