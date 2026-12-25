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
HOME = Path.home()
WORKBUDDY = HOME / ".workbuddy"
LOCAL_MARKET = WORKBUDDY / "plugins" / "marketplaces" / "workbuddy-plugins-local"
PLUGIN_SRC = ROOT / "plugins" / NAME
SKILL_SRC = PLUGIN_SRC / "skills" / NAME
DSH_SRC = ROOT / "integrations" / "dsh"
DSH_HOME = HOME / ".dsh"
DSH_PROFILE = DSH_HOME / "profiles" / os.getenv("DSH_PROFILE", "desktop")
MARKER_BEGIN = "# >>> zhiyu-rag-dsh >>>"
MARKER_END = "# <<< zhiyu-rag-dsh <<<"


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


def write_json(path, data):
    original = path.read_bytes() if path.exists() else None
    atomic_json(path, data, original)


def read_json(path):
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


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


def copy_tree(src, dst):
    """Copy files without deleting extra files already in dst. Returns True if changed."""
    files = sorted(p for p in src.rglob("*") if p.is_file())
    for src_file in files:
        target = dst / src_file.relative_to(src)
        if target.is_symlink():
            raise SystemExit("Refusing to replace a symlink: " + str(target))
    changed = False
    for src_file in files:
        target = dst / src_file.relative_to(src)
        if target.is_file() and target.read_bytes() == src_file.read_bytes():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, target)
        print("Installed", target)
        changed = True
    return changed


def write_text_if_changed(path, text):
    if path.is_symlink():
        raise SystemExit("Refusing to replace a symlink: " + str(path))
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("Installed", path)


def extra_args(spec):
    return list(spec["args"][3:])


def launcher_payload(spec):
    data = {"root": str(ROOT), "python": str(PY), "args": extra_args(spec), "cwd": str(ROOT)}
    if "env" in spec:
        data["env"] = spec["env"]
    return data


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
    """Register MCP and install the WorkBuddy skill plugin into the local market."""
    manifest = PLUGIN_SRC / ".codebuddy-plugin" / "plugin.json"
    if not manifest.is_file():
        raise SystemExit("Missing WorkBuddy plugin manifest: " + str(manifest))
    merge(WORKBUDDY / "mcp.json", spec)
    target = LOCAL_MARKET / NAME
    copy_tree(PLUGIN_SRC, target)
    write_json(target / "zhiyu.json", launcher_payload(spec))
    register_local_marketplace(read_json(manifest))
    print("WorkBuddy plugin ready at", target)
    print("Restart WorkBuddy to enable the skill.")


def install_claude_plugin(spec):
    """Register MCP and install the Claude Code plugin manifest and skill."""
    merge(HOME / ".claude.json", spec)
    target = HOME / ".claude" / "plugins" / "local" / NAME
    copy_tree(PLUGIN_SRC, target)
    write_json(target / "zhiyu.json", launcher_payload(spec))
    copy_tree(SKILL_SRC, HOME / ".claude" / "skills" / NAME)
    print("Claude Code plugin ready at", target)
    print("Restart Claude Code to enable the skill.")


def install_gemini_plugin(spec):
    """Register MCP and install the Gemini CLI extension and skill."""
    merge(HOME / ".gemini" / "settings.json", spec)
    target = HOME / ".gemini" / "extensions" / NAME
    copy_tree(PLUGIN_SRC, target)
    write_json(target / "zhiyu.json", launcher_payload(spec))
    copy_tree(SKILL_SRC, HOME / ".gemini" / "skills" / NAME)
    print("Gemini CLI extension ready at", target)
    print("Restart Gemini CLI to enable the skill.")


def install_cursor_plugin(spec):
    """Register MCP and install a Cursor rule with the retrieval guidance."""
    merge(HOME / ".cursor" / "mcp.json", spec)
    body = SKILL_SRC.joinpath("SKILL.md").read_text(encoding="utf-8")
    header = ("---\ndescription: Use the local zhiyu-rag MCP server to search local "
              "documents and cite passages\nglobs: **/*\nalwaysApply: false\n---\n\n")
    write_text_if_changed(HOME / ".cursor" / "rules" / (NAME + ".mdc"), header + body)
    print("Cursor rule ready. Restart Cursor to enable the MCP server.")


def install_agents_skill():
    """Install the shared Agent Skills package under ~/.agents/skills."""
    target = HOME / ".agents" / "skills" / NAME
    copy_tree(SKILL_SRC, target)
    icon = PLUGIN_SRC / "assets" / "icon.png"
    if icon.is_file():
        shutil.copy2(icon, target / "icon.png")
    print("Agent skill ready at", target)


def install_dsh_plugin(spec):
    """Install the DSH user skill and Cordis bundle, and register the stdio MCP server."""
    if not DSH_SRC.is_dir():
        raise SystemExit("Missing DSH bundle source: " + str(DSH_SRC))
    copy_tree(DSH_SRC / "skills" / NAME, DSH_HOME / "skills" / NAME)
    bundle = DSH_PROFILE / "plugins" / "zhiyu-rag-dsh"
    copy_tree(DSH_SRC, bundle)
    config = {
        "python": str(PY),
        "args": ["-X", "utf8", str(ROOT / "mcp_server.py")] + extra_args(spec),
        "cwd": str(ROOT),
    }
    if "env" in spec:
        config["env"] = spec["env"]
    write_json(bundle / "zhiyu-config.json", config)
    pkg_path = DSH_PROFILE / "package.json"
    if pkg_path.is_file():
        pkg = read_json(pkg_path)
        deps = pkg.setdefault("dependencies", {})
        deps["zhiyu-rag-dsh"] = "file:" + bundle.as_posix()
        bundles = pkg.setdefault("dsh", {}).setdefault("profile", {}).setdefault("bundles", [])
        if "zhiyu-rag-dsh" not in bundles:
            bundles.append("zhiyu-rag-dsh")
        write_json(pkg_path, pkg)
    patch_path = DSH_PROFILE / "cordis.patch.yml"
    original = patch_path.read_text(encoding="utf-8") if patch_path.is_file() else ""
    block = "\n".join([
        MARKER_BEGIN,
        "- insert:",
        "    - id: zhiyu-rag",
        "      name: zhiyu-rag-dsh",
        MARKER_END,
    ])
    if MARKER_BEGIN not in original:
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        write_text_if_changed(patch_path, original.rstrip() + "\n\n" + block + "\n")
    print("DSH plugin ready at", bundle)
    print("Restart DSH to enable the skill and MCP server.")


def main():
    targets = [
        "codex", "workbuddy",
        "workbuddy-plugin", "claude-plugin", "gemini-plugin",
        "cursor-plugin", "dsh-plugin", "agents-skill", "all-plugins",
    ]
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
            cmd.add_argument("client", choices=targets)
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
    elif args.client == "workbuddy-plugin":
        install_workbuddy_plugin(spec)
    elif args.client == "claude-plugin":
        install_claude_plugin(spec)
    elif args.client == "gemini-plugin":
        install_gemini_plugin(spec)
    elif args.client == "cursor-plugin":
        install_cursor_plugin(spec)
    elif args.client == "dsh-plugin":
        install_dsh_plugin(spec)
    elif args.client == "agents-skill":
        install_agents_skill()
    elif args.client == "all-plugins":
        install_workbuddy_plugin(spec)
        install_claude_plugin(spec)
        install_gemini_plugin(spec)
        install_cursor_plugin(spec)
        install_dsh_plugin(spec)
        install_agents_skill()
    elif args.client == "workbuddy":
        merge(WORKBUDDY / "mcp.json", spec)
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
