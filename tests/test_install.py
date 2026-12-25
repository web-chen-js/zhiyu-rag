"""One-line WorkBuddy plugin installer."""
import json
import shutil
from pathlib import Path

import zhiyu


def test_install_workbuddy_plugin(monkeypatch, tmp_path):
    fake_home = tmp_path / "home"
    fake_repo = tmp_path / "repo"
    shutil.copytree(Path(zhiyu.__file__).parent / "plugins", fake_repo / "plugins")
    (fake_repo / ".venv" / "Scripts").mkdir(parents=True)
    fake_py = fake_repo / ".venv" / "Scripts" / "python.exe"
    fake_py.write_text("")
    monkeypatch.setattr(zhiyu, "ROOT", fake_repo)
    monkeypatch.setattr(zhiyu, "PY", fake_py)
    monkeypatch.setattr(zhiyu, "WORKBUDDY", fake_home / ".workbuddy")
    monkeypatch.setattr(zhiyu, "LOCAL_MARKET", fake_home / ".workbuddy" / "plugins" / "marketplaces" / "workbuddy-plugins-local")

    spec = {"command": str(fake_py), "args": ["-X", "utf8", str(fake_repo / "mcp_server.py")]}
    zhiyu.install_workbuddy_plugin(spec)
    zhiyu.install_workbuddy_plugin(spec)

    mcp = json.loads((fake_home / ".workbuddy" / "mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["zhiyu-rag"] == spec
    market = json.loads((zhiyu.LOCAL_MARKET / ".codebuddy-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert [p["name"] for p in market["plugins"]] == ["zhiyu-rag"]
    plugin = zhiyu.LOCAL_MARKET / "zhiyu-rag"
    assert (plugin / "skills" / "zhiyu-rag" / "SKILL.md").is_file()
    assert (plugin / "ai.workbuddy" / "assets" / "icon.svg").is_file()
    assert (plugin / ".codebuddy-plugin" / "plugin.json").is_file()
