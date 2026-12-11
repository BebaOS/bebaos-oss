#!/bin/bash
# Phiên Wayland của BebaOS: greetd chạy file này dưới user admin.
# Chỉ đặt biến môi trường rồi giao cho labwc. Thanh trên cùng, thông báo, khoá màn hình, Bé Ba và HUD được labwc
# khởi động từ /etc/bebaos/labwc/autostart, lúc màn hình đã sẵn sàng.
export XDG_SESSION_TYPE=wayland
export XDG_CURRENT_DESKTOP=BebaOS:wlroots
export QT_QPA_PLATFORM=wayland
export GDK_BACKEND=wayland,x11
export MOZ_ENABLE_WAYLAND=1
# Bo go tieng Viet (fcitx5 + Unikey) cho ung dung GTK/Qt/XWayland; fcitx5 duoc labwc autostart khoi dong
export GTK_IM_MODULE=fcitx
export QT_IM_MODULE=fcitx
export XMODIFIERS=@im=fcitx
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
mkdir -p "$XDG_RUNTIME_DIR" && chmod 0700 "$XDG_RUNTIME_DIR"

# Ban Desktop: giao dien kieu macOS tren Wayfire (hieu ung, lam mo nen thanh). Ban khac, hoac may chua co wayfire: labwc nhu cu.
if [ "$(cat /etc/bebaos/edition 2>/dev/null)" = desktop ] && command -v wayfire >/dev/null 2>&1; then
    export BEBAOS_LOOK=mac
    export XDG_CURRENT_DESKTOP=BebaOS:wlroots:Wayfire
    # GTK doc /etc/bebaos/look-mac/gtk-3.0/settings.ini: nut dong/thu/phong ben trai, che do toi
    export XDG_CONFIG_DIRS="/etc/bebaos/look-mac:${XDG_CONFIG_DIRS:-/etc/xdg}"
    CFG=/etc/bebaos/wayfire/wayfire.ini
    # May khong co GPU that (khong co /dev/dri/renderD*) hoac nguoi dung tao ~/.config/bebaos/eco: bo lam mo nen,
    # chi giu hieu ung mo dan, de may yeu van muot.
    if ! ls /dev/dri/renderD* >/dev/null 2>&1 || [ -e "$HOME/.config/bebaos/eco" ]; then
        CFG="$XDG_RUNTIME_DIR/wayfire-eco.ini"
        sed -e 's/ blur / /' -e 's/^open_animation = .*/open_animation = fade/' -e 's/^close_animation = .*/close_animation = fade/' \
            /etc/bebaos/wayfire/wayfire.ini > "$CFG"
    fi
    # Chu mem kieu macOS: xam, hinting nhe, khong vien mau
    mkdir -p "$HOME/.config/fontconfig/conf.d"
    cp -n /etc/bebaos/look-mac/fonts-mac.conf "$HOME/.config/fontconfig/conf.d/99-bebaos-mac.conf" 2>/dev/null || true
    exec wayfire -c "$CFG"
fi
exec labwc -C /etc/bebaos/labwc
