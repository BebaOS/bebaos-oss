# BebaOS

**A hardened Debian 13 operating system with "Bé Ba", an on-device AI assistant.**
**Hệ điều hành Debian 13 bảo mật cao, tích hợp trợ lý AI "Bé Ba" chạy ngay trên máy.**

[English](#english) | [Tiếng Việt](#tieng-viet)

Website: https://bebaos.io.vn · Docs: https://bebaos.io.vn/docs/en/ · Latest release: **1.0.2** (2026-11-28)

---

<a id="english"></a>
## English

BebaOS is a Linux distribution built on **Debian 13 (Trixie)**. It ships a Wayland desktop with a JARVIS-style HUD, layered security inspired by Astra Linux, and **Bé Ba**, a bilingual (English / Vietnamese) voice assistant that runs locally. Your voice and data never leave the machine.

### Editions in this repository

| Edition | Interface | Installer |
|---|---|---|
| **Desktop** | macOS-style Wayland desktop (Wayfire) + Bé Ba + apps | Calamares |
| **Minimal** | Terminal | debian-installer (text) |
| **Server** | Terminal, server package set | debian-installer (text) |

All three are free and built from this repository. **BebaOS Enterprise** (SOC tooling, licensing, private AI features) is a separate commercial product and is **not** part of this repository.

### Features

- **Bé Ba voice assistant** (`beba-voice/`): listens (faster-whisper), sees (camera, face and hand-gesture recognition), speaks (VieNeu-TTS with espeak-ng fallback). Controls the system from an allow-list of commands, sets reminders, does math, reads the screen, checks the weather.
- **Bé Ba core** (`beba-ai/`): OODA-loop brain on a local LLM through Ollama, continuous learning of CPU/RAM baselines and repeated attack patterns, multi-port I/O (network, serial/UART, USB/HID, audio, Wayland).
- **JARVIS HUD** (`desktop-shell/jarvis-hud/`): arc-reactor core that changes color while listening / thinking / speaking, step-by-step task panel, CPU/GPU/RAM/disk charts, conversation log.
- **Layered security** (`security/`): nftables default-deny (IPv4 + IPv6) with a dynamic blocklist, kernel sysctl hardening and lockdown, AppArmor, auditd, a Zero-Trust policy engine against prompt injection, and three security levels (`beba-security-level basic|enhanced|maximum`).
- **Clean Debian**: Bé Ba's Python packages live only in `/opt/bebaos/venv`; services run as a normal user, not root.
- **Signed OTA updates** (`packaging/`): everything BebaOS adds is one Debian package, `bebaos-core`. Machines check every 6 hours, verify the signed manifest, then install.
- **i18n** (`i18n/`): GNU gettext + JSON catalogs, `en_US` by default, `vi_VN` with fcitx5-unikey.
- **App SDK** (`sdk/`): `.bebaapp` app bundle format.
- **Fast downloader** (`tools/tai-nhanh.sh`, `beba-downloader/`, `tools/tai-nhanh-ext/`): multi-connection ISO download with checksum verification, plus a browser extension.

### Repository layout

```text
.github/workflows/   CI: syntax checks, bebaos-core.deb build, manual ISO build
assets/voices/       Bundled English / Vietnamese voice samples
base-system/         live-build config for Debian 13, editions, Calamares
beba-ai/             Bé Ba core (brain, skills, memory, learning, I/O, security)
beba-voice/          Bé Ba voice assistant (user service, own venv)
beba-downloader/     Local multi-connection downloader UI
branding/            os-release and logo
compositor/          labwc / Wayfire configuration
config/              External config (bebaos.toml, security_rules.toml)
desktop-shell/       HUD, welcome OOBE, waybar, greetd, session scripts
hardware/            udev rules and firmware package lists
i18n/                Translations (en_US, vi_VN)
packaging/           bebaos-core.deb packaging, maintainer scripts, public archive key
sdk/                 .bebaapp SDK
security/            AppArmor, nftables, auditd, sysctl, security levels, maintenance timers
tools/               Version bump, fast downloader, browser extension
web-ota/             Documentation sources, changelogs, doc/index generators
```

### Build

ISO images are built by GitHub Actions (**Actions > BebaOS CI & Manual ISO Release > Run workflow**, or by pushing a `v*` tag). To build locally on Debian 13:

```bash
cd base-system
sudo EDITION=desktop ./build-iso.sh     # desktop | minimal | server
```

Build the update package:

```bash
packaging/build-deb.sh                  # writes dist/bebaos-core_<version>_all.deb
```

### Download

Official ISO images, `.deb` packages, SHA256SUMS and signatures: https://bebaos.io.vn

### License

BebaOS is free software released under the **GNU General Public License v3.0 or later** (see [LICENSE](LICENSE)); the Debian machine-readable copyright file is `packaging/debian/copyright`. Contributions are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).

The names "BebaOS" and "Bé Ba" and the BebaOS logo identify the official project. You may fork and redistribute the code under the GPL, but a modified distribution should use its own name and logo so users can tell it apart from official BebaOS releases.

---

<a id="tieng-viet"></a>
## Tiếng Việt

BebaOS là bản phân phối Linux xây trên **Debian 13 (Trixie)**: giao diện Wayland có HUD kiểu JARVIS, bảo mật nhiều lớp lấy cảm hứng từ Astra Linux, và **Bé Ba**, trợ lý giọng nói song ngữ Anh - Việt chạy ngay trên máy. Giọng nói và dữ liệu của bạn không rời khỏi máy.

### Các bản trong repo này

| Bản | Giao diện | Trình cài |
|---|---|---|
| **Desktop** | Desktop Wayland kiểu macOS (Wayfire) + Bé Ba + ứng dụng | Calamares |
| **Minimal** | Terminal | debian-installer (văn bản) |
| **Server** | Terminal, bộ gói cho máy chủ | debian-installer (văn bản) |

Cả ba bản đều miễn phí và build từ repo này. **BebaOS Enterprise** (công cụ SOC, bản quyền, tính năng AI riêng) là sản phẩm thương mại riêng, **không** nằm trong repo này.

### Tính năng

- **Trợ lý giọng nói Bé Ba** (`beba-voice/`): nghe (faster-whisper), nhìn (camera, nhận mặt, cử chỉ tay), nói (VieNeu-TTS, dự phòng espeak-ng). Điều khiển máy theo danh sách lệnh cho phép, nhắc việc, tính toán, đọc màn hình, xem thời tiết.
- **Lõi Bé Ba** (`beba-ai/`): bộ não vòng OODA trên LLM cục bộ qua Ollama, tự học ngưỡng CPU/RAM và mẫu tấn công lặp lại, I/O đa cổng (mạng, serial/UART, USB/HID, âm thanh, Wayland).
- **HUD JARVIS** (`desktop-shell/jarvis-hud/`): lõi arc-reactor đổi màu theo trạng thái nghe / nghĩ / nói, khung tác vụ từng bước, biểu đồ CPU/GPU/RAM/đĩa, nhật ký hội thoại.
- **Bảo mật nhiều lớp** (`security/`): nftables chặn mặc định (IPv4 + IPv6) kèm danh sách chặn động, cứng hóa kernel bằng sysctl và lockdown, AppArmor, auditd, policy engine Zero-Trust chống prompt injection, ba mức bảo mật (`beba-security-level basic|enhanced|maximum`).
- **Debian sạch**: gói Python của Bé Ba chỉ nằm trong `/opt/bebaos/venv`; dịch vụ chạy dưới user thường, không phải root.
- **Cập nhật OTA có chữ ký** (`packaging/`): mọi thứ BebaOS thêm vào là một gói Debian `bebaos-core`. Máy tự kiểm 6 tiếng một lần, xác minh manifest có chữ ký rồi tự cài.
- **Đa ngôn ngữ** (`i18n/`): GNU gettext + JSON, mặc định `en_US`, hỗ trợ `vi_VN` và bộ gõ fcitx5-unikey.
- **SDK ứng dụng** (`sdk/`): định dạng gói ứng dụng `.bebaapp`.
- **Tải nhanh** (`tools/tai-nhanh.sh`, `beba-downloader/`, `tools/tai-nhanh-ext/`): tải ISO nhiều luồng, kiểm checksum, kèm tiện ích trình duyệt.

### Build

ISO được build bằng GitHub Actions (**Actions > BebaOS CI & Manual ISO Release > Run workflow**, hoặc gắn tag `v*`). Build trên máy Debian 13:

```bash
cd base-system
sudo EDITION=desktop ./build-iso.sh     # desktop | minimal | server
```

Build gói cập nhật:

```bash
packaging/build-deb.sh                  # tạo dist/bebaos-core_<version>_all.deb
```

### Tải về

ISO chính thức, gói `.deb`, SHA256SUMS và chữ ký: https://bebaos.io.vn

### Giấy phép

BebaOS là phần mềm tự do, phát hành theo **GNU General Public License v3.0 trở lên** (xem [LICENSE](LICENSE)); file bản quyền chuẩn Debian ở `packaging/debian/copyright`. Rất hoan nghênh mọi người cùng đóng góp, xem [CONTRIBUTING.md](CONTRIBUTING.md).

Tên "BebaOS", "Bé Ba" và logo BebaOS dùng để nhận diện dự án chính thức. Bạn được fork và phân phối lại code theo GPL, nhưng bản phân phối đã sửa đổi nên dùng tên và logo riêng để người dùng phân biệt với bản BebaOS chính thức.

---

BebaOS is a product of **OmniChannel Holdings LLC**, 276 Fifth Avenue, Suite 704, New York, NY 10001, USA · duong@bebaos.io.vn
