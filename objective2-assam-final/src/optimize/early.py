"""
src/optimize/early.py - lets a stage script be started early (in parallel with an earlier stage) without the chain repeating it.
claim(out): returns False (skip) if `out` already exists; if another process holds `<out>.running` and is alive, waits for `out`
and returns False; otherwise writes the marker and returns True. release(out) removes the marker. Inputs and outputs are unchanged.
"""
import os
import time
from pathlib import Path


def _alive(pid):
    try:
        import subprocess
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
        return str(pid) in r.stdout
    except Exception:
        return False


def claim(out) -> bool:
    out = Path(out)
    mark = out.with_suffix(out.suffix + ".running")
    if out.exists():
        print("skip (already complete):", out.name, flush=True)
        return False
    if mark.exists():
        pid = int(mark.read_text().strip() or 0)
        while _alive(pid) and not out.exists():
            time.sleep(20)
        if out.exists():
            print("skip (completed by early run):", out.name, flush=True)
            return False
    mark.write_text(str(os.getpid()))
    return True


def release(out):
    m = Path(out).with_suffix(Path(out).suffix + ".running")
    m.unlink(missing_ok=True)
