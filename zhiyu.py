"""Portable launcher. Runs from any directory with the Python standard library."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NAME = "zhiyu-rag"
WORKBUDDY = Path.home() / ".workbuddy"
LOCAL_MARKET = WORKBUDDY / "plugins" / "marketplaces" / "workbuddy-plugins-local"


def run(*args):
    subprocess.run(list(map(str, args)), cwd=ROOT, check=True)


def atomic_json(path, config, original):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump(config, f, ensure_ascii=False, indent=2)
    try:
        if (path.read_bytes() if path.exists() else None) != original:
            raise SystemExit("Configuration changed. Retry.")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    print("Registered in", path)


def register_local_marketplace(info):
    path = LOCAL_MARKET / ".codebuddy-plugin" / "marketplace.json"
    if path.is_symlink():
        raise SystemExit("Refusing to replace a symlink")
    original = path.read_bytes() if path.exists() else None
    data = json.loads(original.decode("utf-8-sig")) if original is not None else {}
    data.setdefault("name", "workbuddy-plugins-local")
    data.setdefault("description", "workbuddy-plugins-local marketplace (auto-generated)")
    plugins = data.setdefault("plugins", [])
    entry = {
        "name": info.get("name", NAME),
        "source": "./" + NAME,
        "description": info.get("description", ""),
        "version": info.get("version"),
    }
    index = next(
        (i for i, item in enumerate(plugins)
         if isinstance(item, dict) and (item.get("name") == entry["name"] or item.get("source") == entry["source"])),
        None,
    )
    if index is None:
        plugins.append(entry)
    elif plugins[index] == entry:
        print("Marketplace entry already up to date")
        return
    else:
        plugins[index] = {**plugins[index], **entry}
    atomic_json(path, data, original)


def install_workbuddy_plugin(spec):
    """Register the MCP server and install the skill plugin into WorkBuddy's local market."""
    source = ROOT / "plugins" / NAME
    manifest = source / ".codebuddy-plugin" / "plugin.json"
    if not manifest.is_file():
        raise SystemExit("Missing WorkBuddy plugin manifest: " + str(manifest))
    target = LOCAL_MARKET / NAME
    files = sorted(p for p in source.rglob("*") if p.is_file())
    for src in files:
        dst = target / src.relative_to(source)
        if dst.is_symlink():
            raise SystemExit("Refusing to replace a symlink: " + str(dst))
    merge(WORKBUDDY / "mcp.json", spec)
    for src in files:
        dst = target / src.relative_to(source)
        if dst.is_file() and dst.read_bytes() == src.read_bytes():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print("Installed", src.relative_to(source).as_posix())
    info = json.loads(manifest.read_text(encoding="utf-8-sig"))
    register_local_marketplace(info)
    print("WorkBuddy plugin ready at", target)
    print("Restart WorkBuddy to enable the skill.")


def merge(path, spec):
    if path.is_symlink():
        raise SystemExit("Refusing to replace a symlink")
    path.parent.mkdir(parents=True, exist_ok=True)
    original = path.read_bytes() if path.exists() else None
    config = json.loads(original.decode("utf-8-sig")) if original is not None else {}
    servers = config.setdefault("mcpServers", {})
    if NAME in servers:
        if servers[NAME] == spec:
            print("Already configured")
            return
        raise SystemExit("Existing zhiyu-rag entry differs. Review it manually.")
    servers[NAME] = spec
    atomic_json(path, config, original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="action", required=True)
    cmds.add_parser("setup").add_argument("--with-chat", action="store_true")
    cmds.add_parser("start")
    search = cmds.add_parser("search")
    search.add_argument("file", type=Path)
    search.add_argument("question")
    for name in ("install", "config"):
        cmd = cmds.add_parser(name)
        if name == "install":
            cmd.add_argument("client", choices=["codex", "workbuddy", "workbuddy-plugin"])
        cmd.add_argument("--allow-root", type=Path)
    args = parser.parse_args()
    if args.action == "setup":
        if not PY.exists():
            run(sys.executable, "-m", "venv", ROOT / ".venv")
        run(PY, "-m", "pip", "install", "-r", "requirements.txt")
        run(PY, "-X", "utf8", "scripts/download_models.py", *(["--with-chat"] if args.with_chat else []))
        return
    if not PY.exists():
        raise SystemExit("Run python zhiyu.py setup first")
    if args.action == "start":
        return run(PY, "-X", "utf8", "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(int(os.getenv("ZHIYU_PORT", "8766"))))
    if args.action == "search":
        return run(PY, "-X", "utf8", "ask_file.py", args.file.resolve(strict=True), args.question)
    argv = ["-X", "utf8", str(ROOT / "mcp_server.py")]
    if args.allow_root:
        folder = args.allow_root.resolve(strict=True)
        if not folder.is_dir() or folder == folder.parent:
            raise SystemExit("Choose an existing, dedicated folder")
        argv.extend(["--allow-root", str(folder)])
    spec = {"command": str(PY), "args": argv}
    if "ZHIYU_PORT" in os.environ:
        spec["env"] = {"ZHIYU_PORT": str(int(os.environ["ZHIYU_PORT"]))}
    if args.action == "config":
        print(json.dumps({"mcpServers": {NAME: spec}}, indent=2, ensure_ascii=False))
    elif args.client == "workbuddy":
        merge(WORKBUDDY / "mcp.json", spec)
    elif args.client == "workbuddy-plugin":
        install_workbuddy_plugin(spec)
    else:
        exe = shutil.which("codex")
        if not exe:
            raise SystemExit("Install the Codex CLI first")
        servers = json.loads(subprocess.check_output([exe, "mcp", "list", "--json"], encoding="utf8"))
        if any(s["name"] == NAME for s in servers):
            raise SystemExit("Already registered. Inspect with codex mcp get zhiyu-rag")
        run(exe, "mcp", "add", NAME, *(["--env", "ZHIYU_PORT="+spec["env"]["ZHIYU_PORT"]] if "env" in spec else []), "--", PY, *argv)


if __name__ == "__main__":
    main()
