#!/usr/bin/env python3
"""Small authenticated HTTPS PUT endpoint for the EARN ZIP uploader."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import ssl
import tempfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


PORT = int(os.environ.get("UPLOAD_PORT", "8443"))
DESTINATION = Path(os.environ.get("UPLOAD_DESTINATION", "/root/source-upload.zip"))
AUTH_FILE = Path(os.environ.get("UPLOAD_AUTH_FILE", "/etc/earn-http-upload/auth"))
CERT_FILE = Path(os.environ.get("UPLOAD_CERT", "/etc/earn-http-upload/server.crt"))
KEY_FILE = Path(os.environ.get("UPLOAD_KEY", "/etc/earn-http-upload/server.key"))
UPLOAD_PATH = os.environ.get("UPLOAD_PATH", "/upload/source-upload.zip")
MAX_BYTES = int(os.environ.get("UPLOAD_MAX_BYTES", str(50 * 1024 * 1024 * 1024)))
PBKDF2_ROUNDS = 240_000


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


def authorized(header: str | None) -> bool:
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
    return hmac.compare_digest(username, expected_user) and hmac.compare_digest(
        actual_hash, expected_hash
    )


class UploadHandler(BaseHTTPRequestHandler):
    server_version = "EARN-HTTPS/1.0"

    def send_json_error(self, status: HTTPStatus, message: str) -> None:
        body = (message + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def check_request(self) -> bool:
        if urlsplit(self.path).path != UPLOAD_PATH:
            self.send_json_error(HTTPStatus.NOT_FOUND, "Not found")
            return False
        if not authorized(self.headers.get("Authorization")):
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
            self.send_json_error(HTTPStatus.LENGTH_REQUIRED, "Content-Length is required")
            return False
        if content_length > MAX_BYTES:
            self.send_json_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "File is too large")
            return False
        self.content_length = content_length
        return True

    def do_PUT(self) -> None:  # noqa: N802
        if not self.check_request():
            return

        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".source-upload-",
                suffix=".part",
                dir=DESTINATION.parent,
                delete=False,
            ) as temporary:
                temporary_path = temporary.name
                remaining = self.content_length
                while remaining:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ConnectionError("upload ended before Content-Length")
                    temporary.write(chunk)
                    remaining -= len(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())

            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, DESTINATION)
            temporary_path = None
            self.send_response(HTTPStatus.CREATED)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception as exc:  # noqa: BLE001
            if temporary_path:
                try:
                    os.unlink(temporary_path)
                except OSError:
                    pass
            self.send_json_error(HTTPStatus.INTERNAL_SERVER_ERROR, "Upload failed")
            self.log_message("upload failed: %s", exc)

    def do_POST(self) -> None:  # noqa: N802
        self.send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Use HTTP PUT")

    def do_GET(self) -> None:  # noqa: N802
        if urlsplit(self.path).path == "/health":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", "3")
            self.end_headers()
            self.wfile.write(b"OK\n")
            return
        self.send_json_error(HTTPStatus.NOT_FOUND, "Not found")

    def log_message(self, format: str, *args: object) -> None:
        # Never log Authorization headers or request bodies.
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
