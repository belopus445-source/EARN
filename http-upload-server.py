#!/usr/bin/env python3
"""Authenticated HTTPS PUT endpoint and archive browser for the EARN uploader."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import html
import json
import os
import secrets
import ssl
import tempfile
import threading
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit


PORT = int(os.environ.get("UPLOAD_PORT", "8443"))
DESTINATION = Path(os.environ.get("UPLOAD_DESTINATION", "/root/source-upload.zip"))
ARCHIVE_DIR = DESTINATION.parent
AUTH_FILE = Path(os.environ.get("UPLOAD_AUTH_FILE", "/etc/earn-http-upload/auth"))
CERT_FILE = Path(os.environ.get("UPLOAD_CERT", "/etc/earn-http-upload/server.crt"))
KEY_FILE = Path(os.environ.get("UPLOAD_KEY", "/etc/earn-http-upload/server.key"))
UPLOAD_PATH = os.environ.get("UPLOAD_PATH", "/upload/source-upload.zip")
MAX_BYTES = int(os.environ.get("UPLOAD_MAX_BYTES", str(50 * 1024 * 1024 * 1024)))
PBKDF2_ROUNDS = 240_000
SESSION_TTL_SECONDS = 8 * 60 * 60

# Only the salted verifier for the web archive browser is kept in source.
WEB_PASSWORD_SALT = bytes.fromhex("2374ebbb5cfd14b1cb2fdfc03ee838ca")
WEB_PASSWORD_HASH = bytes.fromhex(
    "971813d3621259fd38e6cee3a4b27e69c895cbea1ea250815bb941c56106ba93"
)
SESSIONS: dict[str, float] = {}
ARCHIVE_SUFFIXES = (
    ".7z",
    ".bz2",
    ".cab",
    ".gz",
    ".iso",
    ".rar",
    ".tar",
    ".tbz2",
    ".tgz",
    ".xz",
    ".zip",
    ".zst",
)
UPLOAD_STATE_LOCK = threading.Lock()
UPLOAD_STATE = {
    "state": "idle",
    "filename": Path(UPLOAD_PATH).name,
    "received": 0,
    "total": 0,
    "started_at": 0.0,
    "finished_at": 0.0,
    "error": "",
}


def read_auth() -> tuple[str, bytes, bytes]:
    values: dict[str, str] = {}
    with AUTH_FILE.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()

    username = values.get("USER", "root")
    salt = bytes.fromhex(values["SALT"])
    expected = bytes.fromhex(values["HASH"])
    return username, salt, expected


def verify_upload_basic_auth(header: str | None) -> bool:
    if not header or not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
        username, password = decoded.split(":", 1)
        expected_user, salt, expected_hash = read_auth()
    except (ValueError, UnicodeError, binascii.Error, KeyError, OSError):
        return False

    actual_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ROUNDS,
    )
    stored_auth_ok = hmac.compare_digest(username, expected_user) and hmac.compare_digest(
        actual_hash, expected_hash
    )
    # The web password is also accepted for the automated BAT upload. This
    # keeps double-click operation non-interactive without exposing root's
    # SSH password in the client configuration.
    return stored_auth_ok or (
        hmac.compare_digest(username, "root") and verify_web_password(password)
    )


def verify_web_password(password: str) -> bool:
    actual_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        WEB_PASSWORD_SALT,
        PBKDF2_ROUNDS,
    )
    return hmac.compare_digest(actual_hash, WEB_PASSWORD_HASH)


def update_upload_state(**changes: object) -> None:
    with UPLOAD_STATE_LOCK:
        UPLOAD_STATE.update(changes)


def get_upload_status() -> dict[str, object]:
    with UPLOAD_STATE_LOCK:
        status = dict(UPLOAD_STATE)
    total = int(status["total"])
    received = int(status["received"])
    percent = 0
    if total > 0:
        percent = min(100, max(0, round(received * 100 / total, 2)))
    status["active"] = status["state"] == "uploading"
    status["percent"] = percent
    return status


def archive_path(name: str) -> Path | None:
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        return None
    candidate = ARCHIVE_DIR / name
    try:
        resolved_dir = ARCHIVE_DIR.resolve()
        resolved = candidate.resolve()
    except OSError:
        return None
    if resolved.parent != resolved_dir or not resolved.is_file():
        return None
    if not resolved.name.lower().endswith(ARCHIVE_SUFFIXES):
        return None
    return resolved


def archive_entries() -> list[tuple[Path, int, float]]:
    entries: list[tuple[Path, int, float]] = []
    try:
        for candidate in ARCHIVE_DIR.iterdir():
            if not candidate.is_file() or not candidate.name.lower().endswith(ARCHIVE_SUFFIXES):
                continue
            safe = archive_path(candidate.name)
            if safe is None:
                continue
            stat = safe.stat()
            entries.append((safe, stat.st_size, stat.st_mtime))
    except OSError:
        return []
    return sorted(entries, key=lambda item: item[2], reverse=True)


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def page_shell(title: str, body: str) -> bytes:
    document = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>
:root {{ color-scheme: dark; font-family: system-ui, sans-serif; background:#0e1324; color:#edf2ff; }}
body {{ max-width:980px; margin:0 auto; padding:32px 20px; }}
.card {{ background:#19213a; border:1px solid #36466d; border-radius:16px; padding:24px; box-shadow:0 14px 40px #0004; }}
h1 {{ margin-top:0; }}
input {{ width:100%; box-sizing:border-box; padding:12px; margin:8px 0 16px; border-radius:9px; border:1px solid #53658f; background:#0d1325; color:#fff; font-size:16px; }}
button, .button {{ display:inline-block; padding:11px 18px; border:0; border-radius:9px; background:#5be0b6; color:#07151a; font-weight:700; text-decoration:none; cursor:pointer; }}
.error {{ color:#ff98a9; margin-bottom:14px; }}
.muted {{ color:#aab7d7; }}
table {{ width:100%; border-collapse:collapse; }}
th,td {{ text-align:left; padding:13px 8px; border-bottom:1px solid #344262; }}
a {{ color:#77e7c2; }}
.actions {{ display:flex; gap:12px; align-items:center; margin-bottom:20px; }}
.upload-card {{ margin-top:20px; }}
.upload-heading {{ display:flex; justify-content:space-between; gap:12px; align-items:center; margin-bottom:10px; }}
.progress-track {{ width:100%; height:18px; overflow:hidden; border-radius:999px; background:#0b1020; border:1px solid #3b4b73; }}
.progress-fill {{ width:0%; height:100%; border-radius:inherit; background:linear-gradient(90deg,#5be0b6,#77e7c2); transition:width .25s ease; }}
.progress-fill.complete {{ background:#77e7c2; }}
.progress-fill.error {{ background:#ff718b; }}
.progress-meta {{ display:flex; justify-content:space-between; gap:12px; margin-top:8px; }}
</style></head><body>{body}</body></html>"""
    return document.encode("utf-8")


class UploadHandler(BaseHTTPRequestHandler):
    server_version = "EARN-HTTPS/1.0"

    def send_bytes(
        self,
        status: HTTPStatus,
        body: bytes,
        content_type: str = "text/plain; charset=utf-8",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_bytes(
            status,
            body,
            "application/json; charset=utf-8",
            {"Cache-Control": "no-store"},
        )

    def send_error_text(self, status: HTTPStatus, message: str) -> None:
        self.send_bytes(status, (message + "\n").encode("utf-8"))

    def redirect(self, location: str, cookie: str | None = None) -> None:
        headers = {"Location": location}
        if cookie:
            headers["Set-Cookie"] = cookie
        self.send_bytes(HTTPStatus.SEE_OTHER, b"", extra_headers=headers)

    def session_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:  # noqa: BLE001
            return None
        morsel = cookie.get("earn_session")
        if morsel is None:
            return None
        token = morsel.value
        expires = SESSIONS.get(token)
        if expires is None:
            return None
        if expires < time.time():
            SESSIONS.pop(token, None)
            return None
        return token

    def logged_in(self) -> bool:
        return self.session_token() is not None

    def login_page(self, error: str = "") -> bytes:
        error_html = f'<div class="error">{html.escape(error)}</div>' if error else ""
        body = f"""<div class="card" style="max-width:460px;margin:8vh auto">
<h1>EARN archives</h1><p class="muted">Введите пароль для просмотра архивов.</p>
{error_html}<form method="post" action="/login" autocomplete="off">
<label for="password">Пароль</label><input id="password" name="password" type="password" required autofocus>
<button type="submit">Войти</button></form></div>"""
        return page_shell("Вход — EARN archives", body)

    def archive_page(self) -> bytes:
        rows: list[str] = []
        for path, size, modified in archive_entries():
            name = html.escape(path.name)
            href = "/download?name=" + quote(path.name, safe="")
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(modified))
            rows.append(
                f'<tr><td><a href="{href}">{name}</a></td>'
                f"<td>{format_size(size)}</td><td>{when}</td></tr>"
            )
        table = (
            "<table><thead><tr><th>Архив</th><th>Размер</th><th>Изменён</th></tr></thead><tbody>"
            + ("".join(rows) or '<tr><td colspan="3" class="muted">Архивов пока нет.</td></tr>')
            + "</tbody></table>"
        )
        body = f"""<div class="card"><div class="actions"><h1 style="margin:0">EARN archives</h1>
<a class="button" href="/logout">Выйти</a></div>
<p class="muted">Архивы из каталога /root. Нажмите на имя, чтобы скачать файл.</p>{table}</div>
<div class="card upload-card">
<div class="upload-heading"><h2 style="margin:0">Загрузка архива</h2><span id="uploadState" class="muted">Ожидание</span></div>
<div class="progress-track" role="progressbar" aria-label="Прогресс загрузки" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><div id="uploadProgress" class="progress-fill"></div></div>
<div class="progress-meta"><span id="uploadStatus" class="muted">Загрузка ещё не началась.</span><span id="uploadDetails" class="muted">0 B</span></div>
<p class="muted">Прогресс обновляется автоматически во время загрузки через BAT.</p>
</div>
<script>
(() => {{
    const progress = document.getElementById('uploadProgress');
    const progressTrack = progress.parentElement;
    const stateLabel = document.getElementById('uploadState');
    const statusLabel = document.getElementById('uploadStatus');
    const detailsLabel = document.getElementById('uploadDetails');

    function formatBytes(value) {{
        let amount = Number(value) || 0;
        const units = ['B', 'KB', 'MB', 'GB', 'TB'];
        let index = 0;
        while (amount >= 1024 && index < units.length - 1) {{
            amount /= 1024;
            index += 1;
        }}
        return (index === 0 ? Math.round(amount) : amount.toFixed(1)) + ' ' + units[index];
    }}

    async function refreshUploadStatus() {{
        try {{
            const response = await fetch('/upload-status', {{
                cache: 'no-store',
                credentials: 'same-origin'
            }});
            if (!response.ok) {{
                return;
            }}
            const status = await response.json();
            const percent = Math.max(0, Math.min(100, Number(status.percent) || 0));
            const received = Number(status.received) || 0;
            const total = Number(status.total) || 0;
            progress.style.width = percent + '%';
            progressTrack.setAttribute('aria-valuenow', String(Math.round(percent)));
            progress.classList.toggle('complete', status.state === 'completed');
            progress.classList.toggle('error', status.state === 'error');

            if (status.state === 'uploading') {{
                stateLabel.textContent = 'Идёт загрузка';
                statusLabel.textContent = 'Загружается: ' + (status.filename || 'архив');
                detailsLabel.textContent = formatBytes(received) + ' из ' + formatBytes(total) + ' (' + Math.round(percent) + '%)';
            }} else if (status.state === 'completed') {{
                stateLabel.textContent = 'Готово';
                statusLabel.textContent = 'Последняя загрузка завершена';
                detailsLabel.textContent = formatBytes(received) + ' из ' + formatBytes(total) + ' (100%)';
            }} else if (status.state === 'error') {{
                stateLabel.textContent = 'Ошибка';
                statusLabel.textContent = 'Последняя загрузка завершилась ошибкой';
                detailsLabel.textContent = formatBytes(received) + ' из ' + formatBytes(total);
            }} else {{
                stateLabel.textContent = 'Ожидание';
                statusLabel.textContent = 'Загрузка ещё не началась.';
                detailsLabel.textContent = '0 B';
            }}
        }} catch (_error) {{
            // A temporary polling error must not hide the archive list.
        }}
    }}

    refreshUploadStatus();
    window.setInterval(refreshUploadStatus, 1000);
}})();
</script>"""
        return page_shell("Архивы — EARN", body)

    def check_put_request(self) -> bool:
        if urlsplit(self.path).path != UPLOAD_PATH:
            self.send_error_text(HTTPStatus.NOT_FOUND, "Not found")
            return False
        if not verify_upload_basic_auth(self.headers.get("Authorization")):
            self.send_response(HTTPStatus.UNAUTHORIZED)
            self.send_header("WWW-Authenticate", 'Basic realm="EARN upload"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        raw_length = self.headers.get("Content-Length")
        try:
            content_length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            content_length = -1
        if content_length < 0:
            self.send_error_text(HTTPStatus.LENGTH_REQUIRED, "Content-Length is required")
            return False
        if content_length > MAX_BYTES:
            self.send_error_text(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "File is too large")
            return False
        self.content_length = content_length
        return True

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path == "/health":
            self.send_bytes(HTTPStatus.OK, b"OK\n")
            return
        if path == "/upload-status":
            if not self.logged_in():
                self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "login_required"})
                return
            self.send_json(HTTPStatus.OK, get_upload_status())
            return
        if path == "/logout":
            token = self.session_token()
            if token:
                SESSIONS.pop(token, None)
            self.redirect(
                "/",
                "earn_session=deleted; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict",
            )
            return
        if path == "/download":
            if not self.logged_in():
                self.redirect("/")
                return
            name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
            path_to_send = archive_path(name)
            if path_to_send is None:
                self.send_error_text(HTTPStatus.NOT_FOUND, "Archive not found")
                return
            try:
                size = path_to_send.stat().st_size
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                safe_name = path_to_send.name.replace('"', "'").replace("\r", "").replace("\n", "")
                self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
                self.end_headers()
                with path_to_send.open("rb") as source:
                    while chunk := source.read(1024 * 1024):
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except OSError:
                self.send_error_text(HTTPStatus.NOT_FOUND, "Archive not found")
            return
        if path != "/":
            self.send_error_text(HTTPStatus.NOT_FOUND, "Not found")
            return
        self.send_bytes(HTTPStatus.OK, self.archive_page() if self.logged_in() else self.login_page(), "text/html; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        if urlsplit(self.path).path != "/login":
            self.send_error_text(HTTPStatus.NOT_FOUND, "Not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if length < 0 or length > 16 * 1024:
            self.send_error_text(HTTPStatus.BAD_REQUEST, "Invalid login request")
            return
        fields = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
        password = fields.get("password", [""])[0]
        if not verify_web_password(password):
            self.send_bytes(HTTPStatus.UNAUTHORIZED, self.login_page("Неверный пароль."), "text/html; charset=utf-8")
            return
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = time.time() + SESSION_TTL_SECONDS
        self.redirect(
            "/",
            f"earn_session={token}; Max-Age={SESSION_TTL_SECONDS}; Path=/; Secure; HttpOnly; SameSite=Strict",
        )

    def do_PUT(self) -> None:  # noqa: N802
        if not self.check_put_request():
            return
        upload_total = self.content_length
        received = 0
        update_upload_state(
            state="uploading",
            filename=Path(UPLOAD_PATH).name,
            received=0,
            total=upload_total,
            started_at=time.time(),
            finished_at=0.0,
            error="",
        )
        temporary_path: str | None = None
        try:
            ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".source-upload-",
                suffix=".part",
                dir=ARCHIVE_DIR,
                delete=False,
            ) as temporary:
                temporary_path = temporary.name
                remaining = upload_total
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ConnectionError("upload ended before Content-Length")
                    temporary.write(chunk)
                    received += len(chunk)
                    remaining -= len(chunk)
                    update_upload_state(received=received)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, DESTINATION)
            temporary_path = None
            update_upload_state(
                state="completed",
                received=upload_total,
                finished_at=time.time(),
                error="",
            )
            self.send_bytes(HTTPStatus.CREATED, b"")
        except Exception as exc:  # noqa: BLE001
            if temporary_path:
                try:
                    os.unlink(temporary_path)
                except OSError:
                    pass
            update_upload_state(
                state="error",
                received=received,
                finished_at=time.time(),
                error="Upload failed",
            )
            self.send_error_text(HTTPStatus.INTERNAL_SERVER_ERROR, "Upload failed")
            self.log_message("upload failed: %s", exc)

    def log_message(self, format: str, *args: object) -> None:
        # Request paths are logged, but Authorization headers and bodies are not.
        super().log_message(format, *args)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), UploadHandler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=CERT_FILE, keyfile=KEY_FILE)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    print(f"EARN HTTPS upload server listening on 0.0.0.0:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
