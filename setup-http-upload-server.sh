#!/usr/bin/env bash
set -Eeuo pipefail

# Configure an authenticated HTTPS PUT endpoint for the EARN ZIP uploader.
# Run this script on Debian/Ubuntu as root. It reads the upload password from
# stdin when --password-stdin is supplied; the password is never written to
# the repository or printed by this script.

PORT="${1:-8443}"
DESTINATION="${2:-/root/source-upload.zip}"
PASSWORD_MODE="${3:-interactive}"
SERVICE_NAME="earn-http-upload"
SERVICE_SCRIPT="/usr/local/libexec/earn-http-upload.py"
CONFIG_DIR="/etc/earn-http-upload"
AUTH_FILE="${CONFIG_DIR}/auth"
CERT_FILE="${CONFIG_DIR}/server.crt"
KEY_FILE="${CONFIG_DIR}/server.key"
SYSTEMD_UNIT="/etc/systemd/system/${SERVICE_NAME}.service"

if [[ "${EUID}" -ne 0 ]]; then
    echo "ERROR: run this script as root." >&2
    exit 1
fi
if [[ ! "${PORT}" =~ ^[0-9]{1,5}$ ]] || (( PORT < 1 || PORT > 65535 )); then
    echo "ERROR: port must be a number from 1 through 65535." >&2
    exit 1
fi
if [[ "${DESTINATION}" != /* || "${DESTINATION}" == */ ]]; then
    echo "ERROR: destination must be an absolute file path." >&2
    exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
    echo "ERROR: this setup script expects Debian/Ubuntu with apt-get." >&2
    exit 1
fi

missing=()
command -v python3 >/dev/null 2>&1 || missing+=(python3)
command -v openssl >/dev/null 2>&1 || missing+=(openssl)
if ((${#missing[@]})); then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y "${missing[@]}"
fi

if [[ "${PASSWORD_MODE}" == "--password-stdin" ]]; then
    IFS= read -r UPLOAD_PASSWORD
    if [[ -z "${UPLOAD_PASSWORD}" ]]; then
        echo "ERROR: upload password was not supplied on stdin." >&2
        exit 1
    fi
else
    read -r -s -p "HTTPS upload password: " UPLOAD_PASSWORD
    printf '\n' >&2
    if [[ -z "${UPLOAD_PASSWORD}" ]]; then
        echo "ERROR: upload password is empty." >&2
        exit 1
    fi
fi

install -d -o root -g root -m 0700 "${CONFIG_DIR}"
install -d -o root -g root -m 0755 "$(dirname "${SERVICE_SCRIPT}")"
install -d -o root -g root -m 0755 "$(dirname "${DESTINATION}")"
if [[ ! -f /root/http-upload-server.py ]]; then
    echo "ERROR: /root/http-upload-server.py was not uploaded." >&2
    exit 1
fi
install -o root -g root -m 0755 /root/http-upload-server.py "${SERVICE_SCRIPT}"

# Store only a salted PBKDF2 verifier, never the plaintext password.
UPLOAD_PASSWORD="${UPLOAD_PASSWORD}" AUTH_FILE="${AUTH_FILE}" python3 - <<'PY'
import hashlib
import os
import secrets
from pathlib import Path

password = os.environ["UPLOAD_PASSWORD"].encode("utf-8")
salt = secrets.token_bytes(16)
rounds = 240_000
digest = hashlib.pbkdf2_hmac("sha256", password, salt, rounds)
path = Path(os.environ["AUTH_FILE"])
path.write_text(
    "USER=root\n"
    f"ROUNDS={rounds}\n"
    f"SALT={salt.hex()}\n"
    f"HASH={digest.hex()}\n",
    encoding="utf-8",
)
os.chmod(path, 0o600)
PY
unset UPLOAD_PASSWORD

if [[ ! -s "${CERT_FILE}" || ! -s "${KEY_FILE}" ]]; then
    umask 077
    openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 825 \
        -subj "/CN=EARN HTTPS upload" \
        -keyout "${KEY_FILE}" \
        -out "${CERT_FILE}" >/dev/null 2>&1
fi
chmod 0600 "${KEY_FILE}" "${AUTH_FILE}"
chmod 0644 "${CERT_FILE}"

cat > "${SYSTEMD_UNIT}" <<EOF
[Unit]
Description=EARN authenticated HTTPS upload endpoint
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
Group=root
Environment=UPLOAD_PORT=${PORT}
Environment=UPLOAD_DESTINATION=${DESTINATION}
Environment=UPLOAD_AUTH_FILE=${AUTH_FILE}
Environment=UPLOAD_CERT=${CERT_FILE}
Environment=UPLOAD_KEY=${KEY_FILE}
Environment=UPLOAD_PATH=/upload/source-upload.zip
ExecStart=/usr/bin/python3 ${SERVICE_SCRIPT}
Restart=on-failure
RestartSec=3
UMask=0077

[Install]
WantedBy=multi-user.target
EOF
chmod 0644 "${SYSTEMD_UNIT}"

if command -v ufw >/dev/null 2>&1 && ufw status | grep -qi '^Status: active'; then
    ufw allow "${PORT}/tcp"
fi

if command -v systemctl >/dev/null 2>&1; then
    systemctl daemon-reload
    systemctl enable "${SERVICE_NAME}"
    systemctl restart "${SERVICE_NAME}"
    systemctl --no-pager --full status "${SERVICE_NAME}" || true
else
    echo "ERROR: systemctl was not found; cannot install a persistent HTTPS service." >&2
    exit 1
fi

if command -v ss >/dev/null 2>&1; then
    ss -ltn | grep -E ":${PORT}[[:space:]]" || true
fi

echo "HTTPS upload endpoint configured on port ${PORT}."
echo "PUT URL path: /upload/source-upload.zip"
echo "Destination: ${DESTINATION}"
