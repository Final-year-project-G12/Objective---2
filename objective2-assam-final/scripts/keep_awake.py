"""Keeps Windows from sleeping while long runs are active (SetThreadExecutionState ES_CONTINUOUS | ES_SYSTEM_REQUIRED).
The display may still turn off. Stops when results/logs/keep_awake.stop exists; the request ends with the process.
Does not change any power setting. Does not prevent hibernation on critically low battery."""
import ctypes, time
from pathlib import Path
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
stop = Path(__file__).resolve().parent.parent / "results" / "logs" / "keep_awake.stop"
ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
print("keep-awake on", flush=True)
while not stop.exists():
    time.sleep(30)
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
print("keep-awake off", flush=True)
