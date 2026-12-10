#!/usr/bin/env bash
# BebaOS OTA: đọc manifest có chữ ký trên ota.bebaos.io.vn, có bản mới (vá / nhỏ / lớn) thì tự tải gói bebaos-core và cài.
#   beba-ota-update          kiểm tra và cài (systemd timer gọi 6 tiếng một lần)
#   beba-ota-update --check  chỉ kiểm tra, không cài
# Manifest không có chữ ký hợp lệ thì KHÔNG cài gì của BebaOS (chỉ còn cập nhật bảo mật của Debian).
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
CONFIG="${BEBA_CONFIG_FILE:-/etc/bebaos/bebaos.toml}"
KEYRING=/usr/share/keyrings/bebaos-archive-keyring.gpg
STATUS=/var/lib/bebaos/ota-status.json
PKG=bebaos-core
MODE=apply; [ "${1:-}" = "--check" ] && MODE=check
log() { echo "[BebaOS OTA] $*"; }

if [ "$MODE" = apply ]; then
    [ "$(id -u)" = 0 ] || { echo "Cần quyền root: sudo beba-ota-update" >&2; exit 1; }
    exec 9>/run/lock/beba-ota-update.lock
    flock -n 9 || { log "Đang có lần cập nhật khác chạy."; exit 0; }
fi

MANIFEST_URL=$(python3 - "$CONFIG" <<'PY'
import sys, tomllib, pathlib
p = pathlib.Path(sys.argv[1])
d = tomllib.loads(p.read_text()) if p.exists() else {}
print(d.get("ota", {}).get("manifest_url", "https://ota.bebaos.io.vn/v1/desktop/manifest.json"))
PY
)
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
INSTALLED=$(dpkg-query -W -f='${Version}' "$PKG" 2>/dev/null || echo 0)
STATE=unknown; LATEST=""; TYPE=""; MSG=""; REBOOT=false

status() {  # ghi trạng thái cho waybar / HUD đọc
    [ "$MODE" = apply ] || return 0
    python3 - "$STATUS" "$STATE" "$INSTALLED" "$LATEST" "$TYPE" "$MSG" "$REBOOT" <<'PY'
import json, sys, time, pathlib
f, state, inst, latest, typ, msg, reboot = sys.argv[1:]
pathlib.Path(f).parent.mkdir(parents=True, exist_ok=True)
pathlib.Path(f).write_text(json.dumps({"state": state, "installed": inst, "latest": latest, "release_type": typ,
    "message": msg, "requires_reboot": reboot == "true", "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
}

notify() {  # báo lên màn hình của các user đang đăng nhập
    command -v notify-send >/dev/null || return 0
    for uid in $(loginctl list-users --no-legend 2>/dev/null | awk '{print $1}'); do
        [ -S "/run/user/$uid/bus" ] || continue
        runuser -u "$(id -nu "$uid")" -- env DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
            notify-send -a BebaOS "BebaOS" "$1" >/dev/null 2>&1 || true
    done
}

field() { python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get(sys.argv[2],''))" "$W/manifest.json" "$1"; }

# 1. Manifest + chữ ký
VERIFIED=false
log "Kiểm tra $MANIFEST_URL (đang cài $PKG $INSTALLED)"
if curl -fsSL --connect-timeout 10 --max-time 60 "$MANIFEST_URL" -o "$W/manifest.json" \
   && curl -fsSL --connect-timeout 10 --max-time 60 "$MANIFEST_URL.sig" -o "$W/manifest.json.sig"; then
    if [ ! -f "$KEYRING" ]; then
        STATE=not-configured; MSG="Máy chưa có khóa ký của BebaOS, bỏ qua bản cập nhật BebaOS."
    elif gpgv --keyring "$KEYRING" "$W/manifest.json.sig" "$W/manifest.json" 2>/dev/null; then
        VERIFIED=true
    else
        STATE=bad-signature; MSG="Chữ ký manifest không hợp lệ, KHÔNG cài."
    fi
else
    STATE=offline; MSG="Không kết nối được máy chủ cập nhật."
fi

AVAILABLE=false
if $VERIFIED; then
    LATEST=$(field latest_version); TYPE=$(field release_type); MINV=$(field min_supported_version)
    [ "$(field requires_reboot)" = "True" ] && REBOOT=true
    if [ "$INSTALLED" != 0 ] && [ -n "$MINV" ] && dpkg --compare-versions "$INSTALLED" lt "$MINV"; then
        STATE=reinstall-required; MSG="Bản $INSTALLED quá cũ để cập nhật thẳng lên $LATEST, cần cài lại từ ISO trên bebaos.io.vn."
    elif dpkg --compare-versions "$LATEST" gt "$INSTALLED"; then
        AVAILABLE=true; STATE=available; MSG="Có bản $LATEST ($TYPE)."
    else
        STATE=up-to-date; MSG="Đang dùng bản mới nhất ($INSTALLED)."
    fi
fi
log "$STATE: $MSG"

if [ "$MODE" = check ]; then
    $AVAILABLE && exit 10 || exit 0
fi

# 2. Cài: ưu tiên kho APT có chữ ký; kho chưa có bản đó thì tải gói theo manifest và đối chiếu SHA-256 đã ký
APT=(apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
apt-get update -q || log "apt-get update lỗi, tiếp tục với chỉ mục cũ"
if $AVAILABLE; then
    status; notify "Đang cài BebaOS $LATEST..."
    fail() { STATE=failed; MSG="$1"; status; notify "Cập nhật BebaOS lỗi: $1"; exit 1; }
    CANDIDATE=$(apt-cache policy "$PKG" 2>/dev/null | awk '/Candidate:/{print $2}')
    if [ -n "$CANDIDATE" ] && [ "$CANDIDATE" != "(none)" ] && dpkg --compare-versions "$CANDIDATE" ge "$LATEST"; then
        if [ "$TYPE" = major ]; then "${APT[@]}" full-upgrade || fail "apt full-upgrade không thành công."
        else "${APT[@]}" install "$PKG" || fail "apt install $PKG không thành công."; fi
    else
        URL=$(field deb_url); SUM=$(field deb_sha256)
        [ -n "$URL" ] && [ -n "$SUM" ] || fail "Kho APT chưa có bản $LATEST và manifest thiếu deb_url/deb_sha256."
        curl -fSL --connect-timeout 10 --retry 3 "$URL" -o "$W/$PKG.deb" || fail "Không tải được gói $URL."
        echo "$SUM  $W/$PKG.deb" | sha256sum -c --quiet || fail "Gói tải về sai SHA-256, KHÔNG cài."
        "${APT[@]}" install "$W/$PKG.deb" || fail "Cài gói tải về không thành công."
    fi
    INSTALLED=$(dpkg-query -W -f='${Version}' "$PKG" 2>/dev/null || echo 0)
    if dpkg --compare-versions "$INSTALLED" ge "$LATEST"; then
        STATE=updated; MSG="Đã cài BebaOS $INSTALLED."
        if $REBOOT; then
            touch /run/reboot-required; echo "$PKG" >> /run/reboot-required.pkgs
            MSG="$MSG Khởi động lại máy để hoàn tất."
        fi
    else
        STATE=failed; MSG="Cài xong nhưng phiên bản vẫn là $INSTALLED."
    fi
    notify "$MSG"
fi

# 3. Bản vá bảo mật của Debian (không thêm, không gỡ gói)
"${APT[@]}" upgrade || log "apt-get upgrade lỗi"
status
log "$MSG"
[ "$STATE" = failed ] && exit 1 || exit 0
