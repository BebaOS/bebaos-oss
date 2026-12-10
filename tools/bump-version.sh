#!/usr/bin/env bash
# Tăng phiên bản BebaOS theo quy tắc của anh:
#   nho  (bản vá nhỏ)  x.y.Z -> x.y.(Z+1)   ví dụ 1.0.2 -> 1.0.3
#   lon  (bản vá lớn)  x.y.z -> (x+1).0.0    ví dụ 1.0.3 -> 2.0.0
# Sửa phiên bản gốc ở config/bebaos.toml và branding/os-release, tạo khung changelog.
# (Manifest OTA do web-ota/scripts/publish-update.sh đặt khi phát hành; tên artifact trong CI không gắn phiên bản.)
#   tools/bump-version.sh nho|lon        tools/bump-version.sh --self-test
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

next() {  # <phiên bản hiện tại> <nho|lon> -> phiên bản mới
    local v="$1" kind="$2" IFS=.
    set -- $v
    case "$kind" in
        nho|patch) echo "$1.$2.$(( $3 + 1 ))" ;;
        lon|major) echo "$(( $1 + 1 )).0.0" ;;
        *) echo "kind phải là nho hoặc lon" >&2; return 1 ;;
    esac
}

if [ "${1:-}" = "--self-test" ]; then
    [ "$(next 1.0.2 nho)" = 1.0.3 ] || { echo "FAIL nho"; exit 1; }
    [ "$(next 1.0.3 lon)" = 2.0.0 ] || { echo "FAIL lon"; exit 1; }
    [ "$(next 2.5.9 nho)" = 2.5.10 ] || { echo "FAIL nho carry"; exit 1; }
    echo "self-test OK"; exit 0
fi

KIND="${1:-}"; [ -n "$KIND" ] || { echo "dùng: bump-version.sh nho|lon"; exit 1; }
CUR=$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/config/bebaos.toml" | head -1)
[ -n "$CUR" ] || { echo "không đọc được version trong config/bebaos.toml"; exit 1; }
NEW=$(next "$CUR" "$KIND")

sed -i.bak "s/^version = \"$CUR\"/version = \"$NEW\"/" "$ROOT/config/bebaos.toml" && rm -f "$ROOT/config/bebaos.toml.bak"
sed -i.bak -E "s/$CUR/$NEW/g" "$ROOT/branding/os-release" && rm -f "$ROOT/branding/os-release.bak"
CL="$ROOT/web-ota/changelogs/$NEW.md"
[ -f "$CL" ] || printf '# BebaOS %s\n\n- \n' "$NEW" > "$CL"

echo "BebaOS $CUR -> $NEW ($KIND)"
echo "Tiếp theo: viết $CL, build, rồi phát hành bằng web-ota/scripts/publish-update.sh --type $([ "$KIND" = lon ] && echo major || echo patch) ..."
