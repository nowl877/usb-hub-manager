#!/usr/bin/env bash
set -Eeuo pipefail

REPO="https://raw.githubusercontent.com/nowl877/usb-hub-manager/main"
INSTALL_DIR="/opt/usb-hub-manager"
SERVICE="usb-hub-manager"

if [[ "$EUID" -ne 0 ]]; then
    echo "Ошибка: запусти установщик через sudo"
    exit 1
fi

if [[ -f "$INSTALL_DIR/app.py" ]]; then
    echo "USB HUB Manager уже установлен."
    echo "Существующая установка не будет перезаписана."
    exit 1
fi

echo "=== Установка зависимостей ==="
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3 python3-venv ca-certificates curl \
    iproute2 ethtool usbutils

echo "=== Загрузка USB HUB Manager ==="
mkdir -p "$INSTALL_DIR"

curl -fL --retry 3 \
    "$REPO/app.py" \
    -o "$INSTALL_DIR/app.py"

echo "=== Python ==="
python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install \
    "Flask>=3.0,<4" "pyserial>=3.5,<4"

"$INSTALL_DIR/venv/bin/python" -m py_compile \
    "$INSTALL_DIR/app.py"

echo "=== Создание службы ==="
cat > "/etc/systemd/system/$SERVICE.service" <<SERVICE_EOF
[Unit]
Description=USB HUB Manager Web Interface
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/venv/bin/python $INSTALL_DIR/app.py
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
SERVICE_EOF

systemctl daemon-reload
systemctl enable --now "$SERVICE"

echo
echo "=== УСТАНОВКА ЗАВЕРШЕНА ==="
systemctl --no-pager is-active "$SERVICE"
echo "Адрес сервера:"
hostname -I
echo "Веб-панель: http://IP_СЕРВЕРА:8080"
