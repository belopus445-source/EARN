#!/usr/bin/env bash
set -Eeuo pipefail

# Configure a restricted SFTP drop account for upload-to-github.bat.
# Run this script on a Debian/Ubuntu server as root.

PORT="${1:-22}"
UPLOAD_USER="${2:-filedrop}"
PASSWORD_MODE="${3:-interactive}"
CHROOT_DIR="/srv/${UPLOAD_USER}"
UPLOAD_DIR="${CHROOT_DIR}/upload"
SSHD_CONFIG="/etc/ssh/sshd_config"
MARKER="# EARN restricted SFTP upload account"

if [[ ! "${PORT}" =~ ^[0-9]{1,5}$ ]] || (( PORT < 1 || PORT > 65535 )); then
    echo "ERROR: port must be a number from 1 through 65535." >&2
    exit 1
fi
if [[ ! "${UPLOAD_USER}" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
    echo "ERROR: username contains unsupported characters." >&2
    exit 1
fi

if [[ "${EUID}" -ne 0 ]]; then
    echo "ERROR: run this script as root." >&2
    exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
    echo "ERROR: this setup script expects Debian/Ubuntu with apt-get." >&2
    exit 1
fi

if ! command -v sshd >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y openssh-server
fi

if ! id "${UPLOAD_USER}" >/dev/null 2>&1; then
    useradd --user-group --no-create-home --home-dir "/upload" \
        --shell /usr/sbin/nologin "${UPLOAD_USER}"
else
    usermod --home /upload --shell /usr/sbin/nologin "${UPLOAD_USER}"
fi

UPLOAD_GROUP="$(id -gn "${UPLOAD_USER}")"
if [[ "${PASSWORD_MODE}" == "--password-stdin" ]]; then
    IFS= read -r UPLOAD_PASSWORD
    if [[ -z "${UPLOAD_PASSWORD}" ]]; then
        echo "ERROR: an SFTP password was not supplied on stdin." >&2
        exit 1
    fi
    printf '%s:%s\n' "${UPLOAD_USER}" "${UPLOAD_PASSWORD}" | chpasswd
    # useradd initially creates a locked account; make the new password usable.
    passwd -u "${UPLOAD_USER}" >/dev/null 2>&1 || true
    unset UPLOAD_PASSWORD
else
    echo "Set the SFTP password for ${UPLOAD_USER}."
    passwd "${UPLOAD_USER}"
fi

install -d -o root -g root -m 0755 "${CHROOT_DIR}"
install -d -o "${UPLOAD_USER}" -g "${UPLOAD_GROUP}" -m 0750 "${UPLOAD_DIR}"

if ! grep -Eq '^[[:space:]]*Subsystem[[:space:]]+sftp[[:space:]]+' "${SSHD_CONFIG}"; then
    printf '\nSubsystem sftp internal-sftp\n' >> "${SSHD_CONFIG}"
fi

if grep -Fq "${MARKER}" "${SSHD_CONFIG}"; then
    # Keep reruns idempotent and update the port if the first attempt used another one.
    sed -i "/^${MARKER}$/,/^Match User / s/^Port [0-9][0-9]*/Port ${PORT}/" "${SSHD_CONFIG}"
else
    cat >> "${SSHD_CONFIG}" <<EOF

${MARKER}
Port ${PORT}
Match User ${UPLOAD_USER}
    ChrootDirectory ${CHROOT_DIR}
    ForceCommand internal-sftp -d /upload
    PasswordAuthentication yes
    PubkeyAuthentication no
    PermitTTY no
    X11Forwarding no
    AllowTcpForwarding no
    AllowAgentForwarding no
    PermitTunnel no
EOF
fi

SSHD_BIN="$(command -v sshd)"
"${SSHD_BIN}" -t

if command -v ufw >/dev/null 2>&1 && ufw status | grep -qi '^Status: active'; then
    ufw allow "${PORT}/tcp"
fi

if command -v systemctl >/dev/null 2>&1; then
    if systemctl list-unit-files ssh.service >/dev/null 2>&1; then
        systemctl enable --now ssh
        systemctl restart ssh
    else
        systemctl enable --now sshd
        systemctl restart sshd
    fi
else
    echo "WARNING: systemctl was not found; restart sshd manually." >&2
fi

echo
echo "SFTP is configured on port ${PORT}."
echo "User: ${UPLOAD_USER}"
echo "Upload directory inside SFTP: /upload"
echo "The account is restricted to SFTP and cannot open a shell."
if command -v ss >/dev/null 2>&1; then
    ss -ltn | grep -E ":${PORT}[[:space:]]" || true
fi
