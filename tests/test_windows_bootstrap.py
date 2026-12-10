from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import start_windows
from novadrop.config import load_dotenv, settings_from_env
from start_windows import (
    _CORE_IMPORTS,
    _STAMP_NAME,
    dependencies_ready,
    mark_dependencies_ready,
    parse_env_text,
    prepare_env,
    requirements_fingerprint,
    sqlite_file_from_url,
    upsert_env_text,
    venv_python,
)

ROOT = Path(__file__).resolve().parent.parent


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "app"
    root.mkdir()
    shutil.copyfile(ROOT / ".env.example", root / ".env.example")
    return root


def test_load_dotenv_accepts_windows_notepad_bom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    monkeypatch.delenv("ADMIN_IDS", raising=False)
    monkeypatch.setenv("PORT", "9999")  # real environment must win over .env
    env_file = tmp_path / ".env"
    env_file.write_bytes('\ufeffBOT_TOKEN=12345:abc\r\nADMIN_IDS="900001"\r\nPORT=8080\r\n'.encode("utf-8"))
    load_dotenv(env_file)

    assert os.environ["BOT_TOKEN"] == "12345:abc"
    assert os.environ["ADMIN_IDS"] == "900001"
    assert os.environ["PORT"] == "9999"


def test_prepare_env_first_run_creates_valid_dev_config(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    plan = prepare_env(root, admin_id="777001", port=8095)
    text = plan.path.read_text(encoding="utf-8")
    assert plan.created is True and plan.updated is True
    assert plan.has_bot_token is False and plan.dev_auth is True and plan.port == 8095
    assert "# --- Telegram ---" in text  # template comments survive
    assert "\r" not in text and not text.startswith("\ufeff")
    assert re.search(r"^PAYLOAD_SECRET=[0-9a-f]{64}$", text, re.MULTILINE)
    settings = settings_from_env(parse_env_text(text))
    assert settings.admin_ids == frozenset({777001})
    assert settings.allow_dev_auth is True
    assert settings.timezone().key == "Europe/Moscow"

    second = prepare_env(root, admin_id="777001", port=8095)
    assert second.created is False and second.updated is False
    assert second.values["PAYLOAD_SECRET"] == plan.values["PAYLOAD_SECRET"]


def test_prepare_env_preserves_real_token_and_normalizes_crlf_bom(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    (root / ".env").write_bytes(
        (
            "\ufeff# мой боевой конфиг\r\n"
            "BOT_TOKEN=12345:real_secret\r\n"
            "ADMIN_IDS=111,222\r\n"
            "ADMIN_IDS=333\r\n"
            "PAYLOAD_SECRET=" + "ab" * 32 + "\r\n"
            "ENVIRONMENT=production\r\n"
            "ALLOW_DEV_AUTH=false\r\n"
            "PUBLIC_URL=https://old.example\r\n"
        ).encode("utf-8")
    )
    plan = prepare_env(root, admin_id="222")
    assert plan.created is False and plan.updated is True  # normalizes ADMIN_IDS without touching token/prod flags
    assert plan.values["BOT_TOKEN"] == "12345:real_secret"
    assert plan.values["ADMIN_IDS"] == "333,222"
    assert plan.values["ENVIRONMENT"] == "production"
    assert plan.dev_auth is False
    assert prepare_env(root, admin_id="222").updated is False

    patched = prepare_env(root, admin_id="444", public_url="https://new.trycloudflare.com/", port=8090)
    text = patched.path.read_text(encoding="utf-8")
    values = parse_env_text(text)
    assert values["BOT_TOKEN"] == "12345:real_secret"
    assert values["PAYLOAD_SECRET"] == "ab" * 32
    assert values["ADMIN_IDS"] == "333,222,444"
    assert values["PUBLIC_URL"] == "https://new.trycloudflare.com"
    assert values["PORT"] == "8090"
    assert values["ENVIRONMENT"] == "production"
    assert "# мой боевой конфиг" in text
    assert text.count("ADMIN_IDS=") == 1


def test_prepare_env_switches_tokenless_production_to_browser_dev(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    (root / ".env").write_text(
        "BOT_TOKEN=\nENVIRONMENT=production\nALLOW_DEV_AUTH=false\nPAYLOAD_SECRET=" + "cd" * 32 + "\n",
        encoding="utf-8",
    )
    plan = prepare_env(root, admin_id="900001")
    values = parse_env_text(plan.path.read_text(encoding="utf-8"))
    assert values["ENVIRONMENT"] == "development"
    assert values["ALLOW_DEV_AUTH"] == "true"
    settings = settings_from_env(values)
    assert settings.environment == "development" and settings.allow_dev_auth is True


def test_upsert_env_text_appends_missing_keys() -> None:
    text = upsert_env_text("A=1\nA=2\n# keep\n", {"A": "3", "B": "x=y"})
    assert text == "A=3\n# keep\nB=x=y\n"


def test_paths_and_dependency_stamp(tmp_path: Path) -> None:
    assert venv_python(tmp_path, windows=True) == tmp_path / ".venv" / "Scripts" / "python.exe"
    assert venv_python(tmp_path, windows=False) == tmp_path / ".venv" / "bin" / "python"
    rel = sqlite_file_from_url("sqlite+aiosqlite:///./data/win.db", tmp_path)
    assert rel == (tmp_path / "data" / "win.db").resolve()
    assert sqlite_file_from_url("sqlite+aiosqlite:///:memory:", tmp_path) is None
    assert sqlite_file_from_url("postgresql+asyncpg://u:p@db/novadrop", tmp_path) is None

    # The import probe really passes inside the test venv (including ZoneInfo via tzdata).
    assert subprocess.run([sys.executable, "-c", _CORE_IMPORTS], check=False).returncode == 0

    fake_root = tmp_path / "stamp-root"
    py = venv_python(fake_root, windows=False)
    py.parent.mkdir(parents=True)
    py.write_text("", encoding="utf-8")
    fp = requirements_fingerprint(ROOT / "requirements.txt")
    assert dependencies_ready(fake_root, py, fp) is False

    mark_dependencies_ready(fake_root, fp)
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(start_windows.subprocess, "run", fake_run)
        assert dependencies_ready(fake_root, py, fp) is True
        assert len(calls) == 1 and calls[0][:2] == [str(py), "-c"]
        assert dependencies_ready(fake_root, py, "0" * 64) is False
        assert len(calls) == 1  # stale fingerprint skips the subprocess probe

        (fake_root / ".venv" / _STAMP_NAME).write_text(json.dumps({"broken": True}), encoding="utf-8")
        assert dependencies_ready(fake_root, py, fp) is False
    finally:
        monkeypatch.undo()
