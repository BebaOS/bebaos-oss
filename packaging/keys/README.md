# Khóa ký BebaOS (chỉ khóa CÔNG KHAI)

Đặt file `bebaos-archive-keyring.gpg` (khóa công khai, dạng nhị phân) vào thư mục này.
`packaging/build-deb.sh` sẽ đóng nó vào gói `bebaos-core` cùng nguồn APT `repo.bebaos.io.vn`,
nhờ vậy máy cài từ ISO mới tự nhận và kiểm chữ ký các bản cập nhật.

Lấy khóa trên VPS sau khi chạy `web-ota/scripts/setup-aapanel-vps.sh`:

    gpg --export release@bebaos.io.vn > bebaos-archive-keyring.gpg

KHÔNG bao giờ đưa khóa bí mật (secret key) vào repo.
