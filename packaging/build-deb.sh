#!/usr/bin/env bash
# Đóng toàn bộ phần BebaOS (Bé Ba, beba-ai, HUD, cấu hình, công cụ cập nhật) thành 1 gói bebaos-core_<ver>_all.deb.
# Mỗi bản vá / bản lớn chỉ là 1 phiên bản mới của gói này trên repo.bebaos.io.vn: máy người dùng apt tự tải và cài.
# Dùng: packaging/build-deb.sh [version] [out_dir]   (mặc định version lấy từ config/bebaos.toml)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VER="${1:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/config/bebaos.toml" | head -1)}"
OUT="${2:-$ROOT/dist}"
[ -n "$VER" ] || { echo "Không đọc được version" >&2; exit 1; }
P="$(mktemp -d)/bebaos-core"; mkdir -p "$P/DEBIAN" "$OUT"

inst() { install -D -m "$1" "$2" "$P/$3"; }   # inst <mode> <src> <dst-in-package>
tree() { mkdir -p "$P/$2"; (cd "$1" && find . -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0 | while IFS= read -r -d '' f; do install -D -m 644 "$f" "$P/$2/$f"; done); }

# Mã chương trình (không phải cấu hình)
tree "$ROOT/beba-voice/beba"            opt/bebaos/beba-voice/beba
inst 644 "$ROOT/beba-voice/requirements.txt" opt/bebaos/beba-voice/requirements.txt
inst 644 "$ROOT/beba-voice/requirements-nodeps.txt" opt/bebaos/beba-voice/requirements-nodeps.txt
tree "$ROOT/beba-ai"                    opt/beba-ai
tree "$ROOT/i18n"                       opt/beba-ai/i18n
tree "$ROOT/sdk"                        opt/beba-ai/sdk
rm -f "$P/opt/beba-ai/beba-ai.service"

# Lệnh (đặt ở /usr/bin, gói Debian không ghi vào /usr/local)
inst 755 "$ROOT/desktop-shell/start-bebaos-session.sh"     usr/bin/start-bebaos-session.sh
inst 755 "$ROOT/security/profiles/security-level.sh"       usr/bin/beba-security-level
inst 755 "$ROOT/security/maintenance/bebaos-cache-clean.sh" usr/bin/bebaos-cache-clean
inst 755 "$ROOT/security/maintenance/beba-ota-update.sh"   usr/bin/beba-ota-update
inst 755 "$ROOT/beba-voice/bebaos-ai-setup.sh"             usr/bin/bebaos-ai-setup
inst 755 "$ROOT/packaging/files/bebaos-install-deb"        usr/bin/bebaos-install-deb
inst 755 "$ROOT/packaging/files/bebaos-ota-status"         usr/bin/bebaos-ota-status
inst 755 "$ROOT/packaging/files/beba-hud"                  usr/bin/beba-hud
inst 755 "$ROOT/packaging/files/bebaos-install"            usr/bin/bebaos-install
inst 755 "$ROOT/packaging/files/bebaos-venv-sync"          usr/bin/bebaos-venv-sync

# Dịch vụ systemd
inst 644 "$ROOT/beba-ai/beba-ai.service"                          usr/lib/systemd/system/beba-ai.service
inst 644 "$ROOT/beba-voice/bebaos-ai-setup.service"               usr/lib/systemd/system/bebaos-ai-setup.service
inst 644 "$ROOT/security/maintenance/bebaos-cache-clean.service"  usr/lib/systemd/system/bebaos-cache-clean.service
inst 644 "$ROOT/security/maintenance/bebaos-cache-clean.timer"    usr/lib/systemd/system/bebaos-cache-clean.timer
inst 644 "$ROOT/packaging/files/beba-ota-update.service"          usr/lib/systemd/system/beba-ota-update.service
inst 644 "$ROOT/packaging/files/beba-ota-update.timer"            usr/lib/systemd/system/beba-ota-update.timer
inst 644 "$ROOT/beba-voice/beba-voice.service"                    usr/lib/systemd/user/beba-voice.service

# Bấm đúp file .deb tải từ web là cài
inst 644 "$ROOT/packaging/files/bebaos-install-deb.desktop" usr/share/applications/bebaos-install-deb.desktop
inst 644 "$ROOT/packaging/files/mimeapps.list"              etc/xdg/mimeapps.list

# Be Ba la mot ung dung trong launcher (co ten + icon), khong phai "cua so" chromium
inst 644 "$ROOT/packaging/files/beba-ba.desktop"           usr/share/applications/beba-ba.desktop
# Launcher Spotlight kieu macOS
inst 644 "$ROOT/packaging/files/fuzzel.ini"                etc/skel/.config/fuzzel/fuzzel.ini
# Bo go tieng Viet bat san Unikey cho moi user moi (Calamares + hook deu chep /etc/skel)
inst 644 "$ROOT/packaging/files/skel-fcitx5/profile"       etc/skel/.config/fcitx5/profile
inst 644 "$ROOT/packaging/files/skel-fcitx5/config"        etc/skel/.config/fcitx5/config

# Cấu hình và giao diện ở /etc/bebaos (giữ đường dẫn cũ mà beba-ai đang đọc)
for f in "$ROOT"/config/*.toml; do inst 644 "$f" "etc/bebaos/$(basename "$f")"; done
for f in "$ROOT"/assets/voices/*.wav; do inst 644 "$f" "etc/bebaos/voices/$(basename "$f")"; done
tree "$ROOT/desktop-shell/jarvis-hud"   etc/bebaos/jarvis-hud
tree "$ROOT/desktop-shell/welcome-oobe" etc/bebaos/welcome-oobe
tree "$ROOT/desktop-shell/waybar"       etc/bebaos/waybar
inst 644 "$ROOT/compositor/rc.xml"              etc/bebaos/labwc/rc.xml
inst 644 "$ROOT/compositor/menu.xml"            etc/bebaos/labwc/menu.xml
inst 644 "$ROOT/compositor/autostart"           etc/bebaos/labwc/autostart
inst 644 "$ROOT/compositor/wayfire.ini"         etc/bebaos/wayfire/wayfire.ini
tree "$ROOT/desktop-shell/look-mac"     etc/bebaos/look-mac
inst 644 "$ROOT/packaging/files/bebaos-session.sh"        etc/profile.d/bebaos-session.sh
inst 644 "$ROOT/packaging/files/getty-autologin.conf"     usr/lib/systemd/system/getty@tty1.service.d/override.conf
inst 644 "$ROOT/branding/bebaos-logo-3d.svg"    etc/bebaos/bebaos-logo-3d.svg
inst 644 "$ROOT/security/sysctl/99-bebaos-hardening.conf" etc/sysctl.d/99-bebaos-hardening.conf
inst 644 "$ROOT/security/apparmor/beba-ai.profile"        etc/apparmor.d/opt.beba-ai.beba_daemon
inst 644 "$ROOT/security/audit/bebaos-audit.rules"        etc/audit/rules.d/bebaos-audit.rules
inst 644 "$ROOT/hardware/99-bebaos-io.rules"              usr/lib/udev/rules.d/99-bebaos-io.rules

# os-release của BebaOS (chuyển hướng bản của base-files bằng dpkg-divert trong preinst)
sed -E "s/[0-9]+\.[0-9]+\.[0-9]+/$VER/g" "$ROOT/branding/os-release" > "$P/usr-lib-os-release"
install -D -m 644 "$P/usr-lib-os-release" "$P/usr/lib/os-release"; rm "$P/usr-lib-os-release"

# Kho APT có chữ ký: chỉ bật khi đã có khóa công khai trong packaging/keys/
if [ -f "$ROOT/packaging/keys/bebaos-archive-keyring.gpg" ]; then
  inst 644 "$ROOT/packaging/keys/bebaos-archive-keyring.gpg" usr/share/keyrings/bebaos-archive-keyring.gpg
  inst 644 "$ROOT/packaging/files/bebaos.sources"            etc/apt/sources.list.d/bebaos.sources
else
  echo "CẢNH BÁO: thiếu packaging/keys/bebaos-archive-keyring.gpg, gói này sẽ không tự nhận cập nhật từ repo.bebaos.io.vn" >&2
fi

# Siêu dữ liệu gói
# Debian policy 12.5: copyright file for every package
inst 644 "$ROOT/packaging/debian/copyright" usr/share/doc/bebaos-core/copyright
sed "s/@VERSION@/$VER/; s/@SIZE@/$(du -sk "$P" | cut -f1)/" "$ROOT/packaging/debian/control.in" > "$P/DEBIAN/control"
for s in preinst postinst prerm postrm; do install -m 755 "$ROOT/packaging/debian/$s" "$P/DEBIAN/$s"; done
(cd "$P" && find etc -type f | sed 's|^|/|' | sort) > "$P/DEBIAN/conffiles"

DEB="$OUT/bebaos-core_${VER}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$P" "$DEB" >/dev/null
rm -rf "$(dirname "$P")"
echo "$DEB"
