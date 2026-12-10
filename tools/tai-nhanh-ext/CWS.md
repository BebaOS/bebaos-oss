# Đưa "BebaOS Tải nhanh" lên Chrome Web Store

Dùng chung gói với Firefox: `dist/bebaos-tai-nhanh-<version>.zip` (lệnh đóng gói ở `AMO.md` mục 1).
Chrome bỏ qua `background.scripts` và `browser_specific_settings` (chỉ Firefox dùng).

## 1. Tài khoản (anh tự làm, 1 lần)

1. https://chrome.google.com/webstore/devconsole -> đăng nhập Google -> trả phí đăng ký 5 USD.
2. Bật xác minh 2 bước cho tài khoản Google đó (bắt buộc để nộp).
3. Account: tên nhà phát hành hiển thị `BebaOS` (không dùng tên thật), xác minh email liên hệ.

## 2. Nộp

**Items -> New item** -> tải zip lên.

### Store listing

- **Description:**

> Trình tải file lớn của BebaOS, dùng được cho mọi link.
>
> - Chia file thành đoạn 8MB, tải 8 luồng cùng lúc, đoạn lỗi tự thử lại tới 5 lần. Máy chủ không hỗ trợ tải từng đoạn thì tự tải 1 luồng.
> - Thư mục chứa file có SHA256SUMS (BebaOS, Debian, Ubuntu...) thì đối chiếu SHA-256; file không khớp bị xóa, không lưu ra máy.
> - Tải xong trình duyệt hỏi nơi lưu; bấm Hủy thì file vẫn được giữ để chọn lại.
> - Chuột phải vào link bất kỳ -> "Tải nhanh bằng BebaOS", hoặc bấm biểu tượng và dán link. Link .iso/.deb trên ota.bebaos.io.vn được tự chuyển sang tải nhanh.
> - Quyền tải từ trang khác chỉ xin khi người dùng tải link đầu tiên ngoài BebaOS. Không đọc nội dung trang, không thu thập dữ liệu, không có máy chủ riêng.
>
> Fast downloader for large files from any link: 8 parallel connections, automatic retries, SHA-256 check when the folder has a SHA256SUMS file, and a Save As dialog so you choose where to save. No data collection.

- **Category:** Tools (nhóm Productivity)
- **Language:** Vietnamese
- **Store icon:** `icons/icon-128.png`
- **Screenshots:** `store/screenshot-1280x800.png` (ảnh chụp thật trang tải đang chạy)
- **Official URL / Homepage:** https://bebaos.io.vn
- **Support URL:** https://bebaos.io.vn

### Privacy practices

- **Single purpose:**
  > Tải file lớn từ link người dùng chọn bằng nhiều kết nối song song, kiểm SHA-256 nếu máy chủ công bố, rồi lưu vào nơi người dùng chọn.
- **downloads:**
  > Lưu file đã tải xong vào nơi người dùng chọn (hộp thoại Lưu thành) và hủy lượt tải một luồng của trình duyệt với link ISO/.deb trên ota.bebaos.io.vn để tải lại nhanh hơn.
- **contextMenus:**
  > Thêm mục "Tải nhanh bằng BebaOS" khi người dùng chuột phải vào một link.
- **Host permission** (`https://ota.bebaos.io.vn/*` bắt buộc, `*://*/*` tùy chọn):
  > Gửi yêu cầu HTTP Range song song tới máy chủ chứa file người dùng chọn tải. Quyền mọi trang là tùy chọn, chỉ xin bằng permissions.request khi người dùng tải link đầu tiên ngoài ota.bebaos.io.vn; extension không có content script, không đọc nội dung trang.
- **Remote code:** No, I am not using remote code.
- **Data usage:** không tick mục nào; tick đủ 3 cam kết (không bán dữ liệu, không dùng cho mục đích khác, không dùng để xét tín dụng).
- **Privacy policy URL:** không bắt buộc vì không thu thập dữ liệu.

### Distribution

- Visibility: **Public**. Regions: All regions.

Duyệt thường vài ngày; quyền tùy chọn mọi trang có thể bị duyệt kỹ hơn.
