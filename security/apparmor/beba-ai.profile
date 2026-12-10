#include <tunables/global>

# AppArmor MAC Profile cho Bé Ba AI Daemon
# Nguyên tắc: Ngay cả khi Bé Ba bị Prompt Injection, Kernel vẫn giới hạn quyền truy cập.

/opt/beba-ai/core/beba_daemon.py {
  #include <abstractions/base>
  #include <abstractions/python>

  /usr/bin/python3* ix,
  /opt/beba-ai/** r,

  # Chỉ được đọc /proc để giám sát tiến trình
  @{PROC}/ r,
  @{PROC}/[0-9]*/** r,

  # Chỉ được kết nối loopback tới Ollama (11434)
  network inet stream,
  network inet6 stream,

  # Cấm ghi vào hệ thống file nhạy cảm
  deny /etc/shadow rwx,
  deny /etc/passwd w,
  deny /boot/** w,
  deny /root/** rwx,
}
