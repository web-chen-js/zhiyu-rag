"""Multi-agent plugin installer."""
import json
import shutil
from pathlib import Path

import zhiyu


def setup_fake_env(monkeypatch, tmp_path):
    fake_home = tmp_path / "home"
    fake_repo = tmp_path / "repo"
    src = Path(zhiyu.__file__).parent
    shutil.copytree(src / "plugins", fake_repo / "plugins")
    shutil.copytree(src / "integrations", fake_repo / "integrations")
    (fake_repo / ".venv" / "Scripts").mkdir(parents=True)
    fake_py = fake_repo / ".venv" / "Scripts" / "python.exe"
    fake_py.write_text("")
    dsh_home = fake_home / ".dsh"
    dsh_profile = dsh_home / "profiles" / "desktop"
    dsh_profile.mkdir(parents=True)
    (dsh_profile / "package.json").write_text(
        json.dumps({"name": "dsh-profile-desktop", "dsh": {"profile": {"bundles": []}}, "dependencies": {}}),
        encoding="utf-8",
    )
    (dsh_profile / "cordis.patch.yml").write_text("- id: ui-settings\n", encoding="utf-8")
    monkeypatch.setattr(zhiyu, "ROOT", fake_repo)
    monkeypatch.setattr(zhiyu, "PY", fake_py)
    monkeypatch.setattr(zhiyu, "HOME", fake_home)
    monkeypatch.setattr(zhiyu, "WORKBUDDY", fake_home / ".workbuddy")
    monkeypatch.setattr(zhiyu, "LOCAL_MARKET", fake_home / ".workbuddy" / "plugins" / "marketplaces" / "workbuddy-plugins-local")
    monkeypatch.setattr(zhiyu, "DSH_HOME", dsh_home)
    monkeypatch.setattr(zhiyu, "DSH_PROFILE", dsh_profile)
    return fake_home, fake_repo, fake_py


def test_install_all_plugins(monkeypatch, tmp_path):
    home, repo, py = setup_fake_env(monkeypatch, tmp_path)
    spec = {"command": str(py), "args": ["-X", "utf8", str(repo / "mcp_server.py"), "--allow-root", str(repo / "inbox")]}

    zhiyu.install_workbuddy_plugin(spec)
    zhiyu.install_claude_plugin(spec)
    zhiyu.install_gemini_plugin(spec)
    zhiyu.install_cursor_plugin(spec)
    zhiyu.install_dsh_plugin(spec)
    zhiyu.install_agents_skill()
    # idempotency
    zhiyu.install_dsh_plugin(spec)
    zhiyu.install_workbuddy_plugin(spec)

    for cfg in (".workbuddy/mcp.json", ".claude.json", ".gemini/settings.json", ".cursor/mcp.json"):
        data = json.loads((home / cfg).read_text(encoding="utf-8"))
        assert data["mcpServers"]["zhiyu-rag"] == spec

    assert (home / ".workbuddy/plugins/marketplaces/workbuddy-plugins-local/zhiyu-rag/ai.workbuddy/assets/icon.svg").is_file()
    assert (home / ".claude/skills/zhiyu-rag/SKILL.md").is_file()
    assert (home / ".claude/plugins/local/zhiyu-rag/.claude-plugin/plugin.json").is_file()
    assert (home / ".claude/plugins/local/zhiyu-rag/zhiyu.json").is_file()
    assert (home / ".gemini/extensions/zhiyu-rag/gemini-extension.json").is_file()
    assert (home / ".gemini/skills/zhiyu-rag/SKILL.md").is_file()
    assert (home / ".cursor/rules/zhiyu-rag.mdc").is_file()
    assert (home / ".agents/skills/zhiyu-rag/icon.png").is_file()

    dsh = home / ".dsh"
    assert (dsh / "skills/zhiyu-rag/SKILL.md").is_file()
    bundle = dsh / "profiles/desktop/plugins/zhiyu-rag-dsh"
    assert (bundle / "icon.png").is_file()
    assert (bundle / "lib/index.js").is_file()
    cfg = json.loads((bundle / "zhiyu-config.json").read_text(encoding="utf-8"))
    assert cfg["args"] == spec["args"]
    pkg = json.loads((dsh / "profiles/desktop/package.json").read_text(encoding="utf-8"))
    assert "zhiyu-rag-dsh" in pkg["dsh"]["profile"]["bundles"]
    patch = (dsh / "profiles/desktop/cordis.patch.yml").read_text(encoding="utf-8")
    assert patch.count(zhiyu.MARKER_BEGIN) == 1
    assert "- id: ui-settings" in patch
