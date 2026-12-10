# BebaOS: tren tty1, neu chua co giao dien thi khoi dong phien Wayland (labwc). /etc/profile nap file nay khi dang nhap.
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ] && [ "$(tty 2>/dev/null)" = "/dev/tty1" ] \
   && command -v start-bebaos-session.sh >/dev/null 2>&1; then
    start-bebaos-session.sh
    # labwc thoat (dang xuat hoac loi) thi o lai shell nay de xem/gior loi, khong lap vo han
    echo "[BebaOS] Giao dien da thoat. Go 'start-bebaos-session.sh' de mo lai, hoac 'sudo reboot'."
fi
