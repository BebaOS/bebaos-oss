# Contributing to BebaOS / Đóng góp cho BebaOS

[English](#english) | [Tiếng Việt](#tieng-viet)

<a id="english"></a>
## English

BebaOS is a community operating system built on Debian 13. Everyone who enjoys Linux, security, voice assistants or on-device AI is welcome to help: code, packaging, translations, documentation, testing on real hardware, or bug reports.

### How to contribute

1. Fork the repository and create a branch from `main`.
2. Keep each pull request focused on one change. Explain what it does and how you tested it.
3. Sign off every commit with the [Developer Certificate of Origin](https://developercertificate.org/):
   ```bash
   git commit -s -m "Short description"
   ```
   The sign-off (`Signed-off-by: Your Name <email>`) certifies that you wrote the change or have the right to submit it under the project license.
4. CI must pass (syntax checks and the `bebaos-core.deb` build).

### Guidelines

- Follow Debian conventions: system files under `/usr`, configuration under `/etc` (as conffiles), no writes to the system Python (`pip --break-system-packages` is not allowed).
- Services run as a normal user whenever possible, never as root without a clear reason.
- User-facing strings go through `i18n/` (English first, Vietnamese translation welcome).
- Do not commit secrets, private keys or personal data.

### License of contributions

BebaOS is licensed under the **GNU GPL v3 or later**. By submitting a contribution you agree that it is distributed under the same license (inbound = outbound). Third-party code must have a GPL-3.0-compatible license and keep its original copyright notice.

### Security issues

Please do not open public issues for vulnerabilities. Email **duong@bebaos.io.vn** with details and steps to reproduce.

### Scope

This repository contains the free editions (Desktop, Minimal, Server). BebaOS Enterprise is a separate commercial product and is not developed here.

---

<a id="tieng-viet"></a>
## Tiếng Việt

BebaOS là hệ điều hành cộng đồng trên nền Debian 13. Ai yêu thích Linux, bảo mật, trợ lý giọng nói hay AI chạy trên máy đều có thể cùng phát triển: viết code, đóng gói, dịch, viết tài liệu, thử trên máy thật hoặc báo lỗi.

### Cách đóng góp

1. Fork repo và tạo nhánh từ `main`.
2. Mỗi pull request chỉ làm một việc. Ghi rõ thay đổi gì và đã thử thế nào.
3. Ký tên mọi commit theo [Developer Certificate of Origin](https://developercertificate.org/):
   ```bash
   git commit -s -m "Mô tả ngắn"
   ```
   Dòng `Signed-off-by: Tên <email>` xác nhận bạn tự viết thay đổi hoặc có quyền đóng góp nó theo giấy phép của dự án.
4. CI phải chạy qua (kiểm cú pháp và build gói `bebaos-core.deb`).

### Nguyên tắc

- Theo chuẩn Debian: file hệ thống trong `/usr`, cấu hình trong `/etc` (conffiles), không cài gói vào Python hệ thống (không dùng `pip --break-system-packages`).
- Dịch vụ chạy dưới user thường khi có thể, không chạy root nếu không có lý do rõ ràng.
- Chuỗi hiển thị cho người dùng đi qua `i18n/` (tiếng Anh trước, rất hoan nghênh bản dịch tiếng Việt).
- Không commit bí mật, khóa riêng hay dữ liệu cá nhân.

### Giấy phép của phần đóng góp

BebaOS dùng giấy phép **GNU GPL v3 trở lên**. Khi gửi đóng góp, bạn đồng ý phần đóng góp được phát hành theo cùng giấy phép đó. Code của bên thứ ba phải có giấy phép tương thích GPL-3.0 và giữ nguyên thông báo bản quyền gốc.

### Lỗi bảo mật

Đừng mở issue công khai cho lỗ hổng bảo mật. Gửi email tới **duong@bebaos.io.vn** kèm chi tiết và cách tái hiện.

### Phạm vi

Repo này chứa các bản miễn phí (Desktop, Minimal, Server). BebaOS Enterprise là sản phẩm thương mại riêng, không phát triển ở đây.
