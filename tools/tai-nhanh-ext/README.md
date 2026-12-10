# BebaOS Tải nhanh (extension cho Chrome, Edge, Firefox)

Bản trình duyệt của `tools/tai-nhanh.sh`: tải file lớn từ bất kỳ trang nào bằng 8 luồng song song (mỗi đoạn 8MB, lỗi thì tự thử lại 5 lần). Thư mục chứa file có `SHA256SUMS` (ota.bebaos.io.vn, kho Debian, Ubuntu...) thì kiểm SHA-256 trước khi lưu; file hỏng bị xóa. Tải xong trình duyệt hỏi nơi lưu. Máy chủ không cho tải từng đoạn thì tự tải 1 luồng.

## Dùng

- Bấm link `.iso` hoặc `.deb` trên ota.bebaos.io.vn như bình thường: extension tự hủy lượt tải một luồng của trình duyệt và tải lại nhiều luồng trong một tab riêng.
- Link ở trang khác: chuột phải vào link -> **Tải nhanh bằng BebaOS**. Lần đầu extension xin quyền tải từ mọi trang (chỉ hỏi một lần, gỡ được trong cài đặt extension).
- Hoặc bấm biểu tượng extension, dán link.

Giữ tab tải mở tới khi báo "Xong". Bấm Hủy ở hộp thoại lưu thì file vẫn được giữ, bấm **Chọn nơi lưu** để lưu lại. File tạm nằm trong bộ nhớ riêng của extension và tự xóa sau khi lưu. Extension không đọc nội dung trang web, chỉ tải link người dùng chọn.

## Cài

**Chrome / Edge / Brave / Cốc Cốc** (cài được trên Windows, Mac, Linux):

1. Chép thư mục `tai-nhanh-ext` sang máy (hoặc giải nén file zip).
2. Mở `chrome://extensions` (Edge: `edge://extensions`), bật **Developer mode / Chế độ nhà phát triển**.
3. Bấm **Load unpacked / Tải tiện ích đã giải nén**, chọn thư mục `tai-nhanh-ext`.

**Firefox** (140 trở lên):

- Dùng thử: mở `about:debugging#/runtime/this-firefox` -> **Load Temporary Add-on** -> chọn `manifest.json`. Tắt Firefox là mất.
- Cài lâu dài: Firefox chỉ nhận extension đã được Mozilla ký. Ký miễn phí dạng "unlisted" (không hiện trên cửa hàng) tại addons.mozilla.org/developers, tải file `.xpi` đã ký về rồi kéo vào Firefox.

## Đóng gói zip

```bash
cd tools/tai-nhanh-ext && zip -r ../bebaos-tai-nhanh-ext.zip . -x '*.DS_Store'
```

Test SHA-256 nằm ngoài repo (`../BebaOS-tests/tools/tai-nhanh-ext.test.js`), không đưa lên git.
