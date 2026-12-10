#!/usr/bin/env bash
set -euo pipefail

WORKDIR="$(pwd)/build-iso"
mkdir -p "$WORKDIR"
cd "$WORKDIR"

# Chọn bản: EDITION=desktop (mặc định) | minimal | server. Mỗi bản một file cấu hình ở ../config/editions/.
EDITION="${EDITION:-desktop}"
CONF="../config/editions/$EDITION.conf"
[ -f "$CONF" ] || { echo "Không có bản '$EDITION'. Có: $(ls ../config/editions/*.conf | xargs -n1 basename | sed 's/.conf//' | tr '\n' ' ')"; exit 1; }
WANT_BEBA_CORE=1; BOOTAPPEND_EXTRA=""; HARDWARE_LIST="packages-hardware"; EDITION_LABEL="$EDITION"; EDITION_LISTS=""; INSTALLER="calamares"; FIREWALL_TCP_PORTS=""; WANT_ENTERPRISE=0
. "$CONF"
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' ../../config/bebaos.toml | head -1)

echo "[1/4] lb config cho BebaOS $EDITION_LABEL $VERSION..."
LB=(lb config
  --distribution trixie
  --architectures amd64
  --archive-areas "main contrib non-free non-free-firmware"
  --mirror-bootstrap "http://deb.debian.org/debian/"
  --mirror-chroot "http://deb.debian.org/debian/"
  --mirror-binary "http://deb.debian.org/debian/"
  --binary-image iso-hybrid
  --loadlin false
  --iso-application "BebaOS"
  --iso-volume "BebaOS $EDITION_LABEL $VERSION"
  --bootappend-live "boot=live components username=admin hostname=bebaos apparmor=1 security=apparmor $BOOTAPPEND_EXTRA")
# Trinh cai theo ban:
#   desktop -> Calamares (nut "Install OS" tren ban Live, do hoa): chep ca he thong BebaOS gom desktop.
#   minimal/server (terminal) -> debian-installer van ban: huong dan phan vung (tu dong ca o, hoac thu cong).
# Ca hai chep he thong Live len dia (--debian-installer live) nen may cai ra dung la BebaOS, khong phai Debian tran.
if [ "$INSTALLER" = "d-i" ]; then
  LB+=(--debian-installer live --debian-installer-gui false)
fi
"${LB[@]}"

echo "[2/4] Copying package lists, hooks and slimming rules..."
# Đặt TRƯỚC khi cài gói: dpkg bỏ tài liệu, man, bản dịch (trừ vi, en) ngay khi giải nén gói;
# và đánh dấu để thư viện Python của Bé Ba cài ở lần khởi động đầu thay vì nằm sẵn trong ISO.
BEFORE="config/includes.chroot_before_packages"
mkdir -p "$BEFORE/etc/dpkg/dpkg.cfg.d" "$BEFORE/etc/bebaos"
cp ../config/dpkg/01-bebaos-slim "$BEFORE/etc/dpkg/dpkg.cfg.d/"
touch "$BEFORE/etc/bebaos/defer-venv"
# Danh dau ban de hook cung hoa biet (Enterprise: khong mat khau mac dinh, khoa admin/root, tat tu dang nhap)
echo "$EDITION" > "$BEFORE/etc/bebaos/edition"
mkdir -p config/package-lists config/hooks/normal
# Ghép các mảnh danh sách gói của bản này thành một danh sách cài đặt
for f in $EDITION_LISTS; do cat "../config/package-lists-src/$f.list"; echo; done > config/package-lists/bebaos.list.chroot
cp "../../hardware/$HARDWARE_LIST.list.chroot" config/package-lists/
cp ../config/hooks/normal/*.hook.chroot config/hooks/normal/
chmod +x config/hooks/normal/*.hook.chroot

echo "[3/4] Packaging BebaOS (bebaos-core.deb) and adding ISO-only files..."
# bebaos-core gồm Bé Ba + HUD + desktop: chỉ bản có giao diện (desktop, minimal) mới cài.
# Bản server bỏ qua (gói này phụ thuộc chromium/labwc); Bé Ba không giao diện là gói riêng về sau.
mkdir -p config/packages.chroot
if [ "$WANT_BEBA_CORE" = 1 ]; then
  # +iso: repo.bebaos.io.vn co the da co cung so ban nhung khac noi dung; trung so ban thi apt doi ha cap va lb build dung.
  # dpkg coi 1.0.2+iso > 1.0.2 va < 1.0.3 nen OTA van nang cap binh thuong.
  DEB=$(../../packaging/build-deb.sh "${VERSION}+iso" "$(pwd)/config/packages.chroot")
  echo "bebaos-core" > config/package-lists/bebaos-core.list.chroot
  echo "Built $DEB"
fi
if [ "$WANT_ENTERPRISE" = 1 ]; then
  EDEB=$(../../enterprise/build-deb.sh "$(pwd)/config/packages.chroot")
  echo "bebaos-enterprise" > config/package-lists/bebaos-enterprise.list.chroot
  echo "Built $EDEB"
fi

# Chỉ những file thuộc gói Debian khác (nftables, greetd, calamares) mới chép thẳng vào ISO
CHROOT="config/includes.chroot"
mkdir -p "$CHROOT/etc/calamares/modules"
cp ../../security/firewall/nftables.conf "$CHROOT/etc/nftables.conf"
# Bản cần nhận kết nối vào (Server: SSH) mở đúng các cổng khai trong file bản, ngay sau dòng chặn gói lỗi
if [ -n "$FIREWALL_TCP_PORTS" ]; then
  RULE="        tcp dport { ${FIREWALL_TCP_PORTS// /, } } accept"
  awk -v r="$RULE" '{ print } /ct state invalid drop/ { print r }' "$CHROOT/etc/nftables.conf" > "$CHROOT/etc/nftables.conf.new"
  mv "$CHROOT/etc/nftables.conf.new" "$CHROOT/etc/nftables.conf"
  grep -qF "$RULE" "$CHROOT/etc/nftables.conf" || { echo "Không mở được cổng tường lửa"; exit 1; }
fi
cp ../calamares/partition.conf "$CHROOT/etc/calamares/modules/"

echo "[4/4] Building ISO..."
sudo lb build 2>&1 | tee build.log
ISO="bebaos-${EDITION}-${VERSION}-amd64.iso"
[ -f live-image-amd64.hybrid.iso ] && mv -f live-image-amd64.hybrid.iso "$ISO"
echo "Done! ISO: $WORKDIR/$ISO"
