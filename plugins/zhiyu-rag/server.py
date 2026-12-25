"""Portable stdio launcher embedded in the plugin package.

Reads zhiyu.json (written by `python zhiyu.py install ...`) and forwards to the
user's Zhiyu checkout. Uses only the Python standard library so any Python 3
on PATH can start it.
"""
import json
import os
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
config_path = HERE / "zhiyu.json"
if not config_path.is_file():
    raise SystemExit("Run `python zhiyu.py install <target>` in your Zhiyu checkout first")

cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
entry = Path(cfg["root"]) / "mcp_server.py"
if not entry.is_file():
    raise SystemExit("Zhiyu checkout not found: " + cfg["root"])
if "ZHIYU_PORT" in cfg:
    os.environ.setdefault("ZHIYU_PORT", str(cfg["ZHIYU_PORT"]))
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")
sys.path.insert(0, str(entry.parent))
sys.argv = [str(entry)] + list(cfg.get("args", []))
runpy.run_path(str(entry), run_name="__main__")
