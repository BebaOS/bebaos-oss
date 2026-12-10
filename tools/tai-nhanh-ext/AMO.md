# Đưa "BebaOS Tải nhanh" lên Firefox Add-ons (AMO)

**Đã nộp bản 1.1.0 (Listed) ngày 01/12/2026**: https://addons.mozilla.org/firefox/addon/bebaos-downloader/ (tác giả hiển thị BebaOS, giấy phép All Rights Reserved). Bản mới: tăng `version`, đóng gói như mục 1, vào Developer Hub -> My Add-ons -> Upload New Version.

Đã kiểm bằng công cụ của Mozilla (`web-ext lint`): 0 lỗi, 1 cảnh báo cố ý
(`background.service_worker` dành cho Chrome/Edge; Firefox bỏ qua và dùng `background.scripts`).

## 1. Đóng gói

```bash
cd tools/tai-nhanh-ext && rm -f ../../dist/bebaos-tai-nhanh-1.1.1.zip && mkdir -p ../../dist && zip -r ../../dist/bebaos-tai-nhanh-1.1.1.zip manifest.json bg.js tai.html tai.js sha256.js icons README.md -x '*.DS_Store' '*.claude*'
```

`manifest.json` phải nằm ở gốc file zip (lệnh trên đã đúng). Mỗi lần nộp bản mới phải tăng `version` trong `manifest.json`.

## 2. Chọn kiểu phát hành

- **Unlisted** (khuyên dùng trước): Mozilla ký tự động trong vài phút, không hiện trên cửa hàng.
  Tải file `.xpi` đã ký về, đặt lên `https://ota.bebaos.io.vn/tools/` để người dùng bấm cài.
- **Listed** (hiện trên addons.mozilla.org): người duyệt của Mozilla thử thật. Chỉ nộp sau khi
  ota.bebaos.io.vn đã có ISO và `SHA256SUMS`, nếu không người duyệt bấm thử sẽ không có gì để tải và dễ bị trả về.

## 3. Nộp

1. Đăng nhập https://addons.mozilla.org/developers/ bằng tài khoản Firefox của anh.
2. **Submit a New Add-on** -> chọn Listed hoặc Unlisted -> tải `dist/bebaos-tai-nhanh-1.1.1.zip` lên.
3. Nền tảng: chỉ tick **Firefox** (máy tính). Không tick Android vì chưa thử trên Android.
4. Hỏi mã nguồn (source code): chọn **No**. Code không qua minify hay bundler, người duyệt đọc trực tiếp được.

## 4. Nội dung điền vào trang (Listed)

**Name:** BebaOS Tải nhanh

**Summary** (tối đa 250 ký tự):
> Tải file lớn nhanh bằng nhiều luồng song song, tự thử lại khi rớt mạng, kiểm SHA-256 khi thư mục có SHA256SUMS, và cho chọn nơi lưu. Dùng cho mọi link, tự bắt link ISO của BebaOS.

**Description:**
> Trình tải file lớn của BebaOS, dùng được cho mọi link.
>
> - Chia file thành đoạn 8MB, tải 8 luồng cùng lúc, đoạn lỗi tự thử lại tới 5 lần. Máy chủ không hỗ trợ tải từng đoạn thì tự tải 1 luồng.
> - Thư mục chứa file có SHA256SUMS (BebaOS, Debian, Ubuntu...) thì đối chiếu SHA-256; file không khớp bị xóa, không lưu ra máy.
> - Tải xong trình duyệt hỏi nơi lưu; bấm Hủy thì file vẫn được giữ để chọn lại.
> - Chuột phải vào link bất kỳ -> "Tải nhanh bằng BebaOS", hoặc bấm biểu tượng và dán link. Link .iso/.deb trên ota.bebaos.io.vn được tự chuyển sang tải nhanh.
> - Quyền tải từ trang khác chỉ xin khi người dùng tải link đầu tiên ngoài BebaOS. Không đọc nội dung trang, không thu thập dữ liệu, không có máy chủ riêng.

**Category:** Download Management
**Homepage:** https://bebaos.io.vn
**Support site:** https://bebaos.io.vn
**Support email:** (anh tự điền địa chỉ hỗ trợ muốn công khai)
**License:** anh chọn (repo chưa có file LICENSE). Nếu muốn mở mã: MIT hoặc MPL-2.0; nếu không: All Rights Reserved.
**Privacy policy:** không cần, vì manifest khai `data_collection_permissions: none`.
**Ảnh chụp màn hình:** chụp thật tab tải đang chạy trên Firefox (1280x800), sau khi ota đã có file để tải.

## 5. Ghi chú cho người duyệt (Notes to Reviewer)

> A download accelerator. Required host permission is only https://ota.bebaos.io.vn: clicking a .iso or .deb
> link there, the browser download is cancelled and erased and tai.html re-downloads it. Any other link is
> downloaded only when the user picks it (context menu "Tải nhanh bằng BebaOS" or pasting it in the toolbar page);
> the optional host permission *://*/* is requested at that moment (permissions.request), so cross-origin Range
> requests and redirects work. tai.html fetches the file with parallel HTTP Range requests into the extension's
> Origin Private File System (single stream if the server has no Range support), verifies SHA-256 against
> SHA256SUMS in the same folder when present (sha256.js is our own plain implementation, no third-party code),
> then saves it with downloads.download({saveAs: true}) and deletes the temporary OPFS file.
> No content scripts, no remote code, no minification, no data collection.
> Test link: https://ota.bebaos.io.vn/releases/desktop/latest/
