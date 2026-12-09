#!/bin/bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p /data/tailscale

if [ "$SCRIPT_DIR" != "/data/tailscale" ] && [ -f "$SCRIPT_DIR/cam_stream.py" ]; then
  cp "$SCRIPT_DIR/cam_stream.py" /data/tailscale/cam_stream.py
fi

if [ -f "$SCRIPT_DIR/hud_zhtw.py" ]; then
  mkdir -p /data/media/0
  cp "$SCRIPT_DIR/hud_zhtw.py" /data/media/0/hud_zhtw.py
  python3 /data/media/0/hud_zhtw.py
fi

if [ ! -x "/data/tailscale/tailscale" ]; then
  echo "正在下載 Tailscale ARM64 執行檔..."
  cd /data/tailscale
  H="https://pkgs.tailscale.com"
  curl -fL "$H/stable/tailscale_1.80.0_arm64.tgz" -o tailscale.tgz
  tar -xzf tailscale.tgz --strip-components=1
  rm -f tailscale.tgz
fi
sudo mount -o remount,rw /

cat << 'SVC1' | sudo tee /etc/systemd/system/tailscaled-custom.service > /dev/null
[Unit]
Description=Tailscale node agent
After=network-online.target
Wants=network-online.target

[Service]
ExecStartPre=/bin/mkdir -p /run/tailscale
ExecStart=/data/tailscale/tailscaled --state=/data/tailscale/tailscaled.state --socket=/run/tailscale/tailscaled.sock
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
SVC1

cat << 'SVC2' | sudo tee /etc/systemd/system/cam-stream.service > /dev/null
[Unit]
Description=Comma 4 Live Camera Stream
After=network-online.target tailscaled-custom.service

[Service]
User=comma
WorkingDirectory=/data/openpilot
Environment="PYTHONPATH=/data/openpilot"
ExecStart=/usr/local/venv/bin/python /data/tailscale/cam_stream.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
SVC2

sudo systemctl daemon-reload
sudo systemctl enable --now tailscaled-custom cam-stream
sudo mount -o remount,ro /

if [ ! -f "/data/tailscale/tailscaled.state" ]; then
  echo "請用手機掃描下方 QR Code 完成 Tailscale 登入："
  sleep 2
  sudo /data/tailscale/tailscale up --qr
fi
echo "✅ 全部遠端控制與攝影機串流服務安裝完成！"
