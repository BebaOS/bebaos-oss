#!/bin/bash
# Lần khởi động đầu có mạng: cài thư viện Python, Ollama (bản chính thức) và tải não cho Bé Ba. Chạy một lần, xong thì ghi dấu.
set -euo pipefail
MARK=/var/lib/bebaos/.ai-setup-done
MODEL="${BEBA_MODEL:-qwen2.5:3b}"
[ -f "$MARK" ] && exit 0
# 1. Thư viện Python của Bé Ba (ISO không mang sẵn để nhẹ)
/usr/bin/bebaos-venv-sync
rm -f /etc/bebaos/defer-venv
# 2. Não: Ollama bản chính thức + mô hình
if ! command -v ollama >/dev/null 2>&1; then
    curl -fsSL https://ollama.com/install.sh | sh
fi
systemctl enable --now ollama.service
for i in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 2; done
ollama pull "$MODEL"
touch "$MARK"
# 3. Bật Bé Ba trong các phiên đang mở (lúc đăng nhập chưa có venv nên Bé Ba chưa chạy được)
for uid in $(loginctl list-users --no-legend 2>/dev/null | awk '{print $1}'); do
    u=$(id -nu "$uid" 2>/dev/null) || continue
    systemctl --machine="$u@" --user start beba-voice.service >/dev/null 2>&1 || true
done
