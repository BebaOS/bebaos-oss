#!/usr/bin/env bash
set -euo pipefail

# Astra-inspired Multi-Level Security Profile Switcher for BebaOS
# Usage: sudo ./security-level.sh [basic|enhanced|maximum]

LEVEL="${1:-enhanced}"

case "$LEVEL" in
  basic)
    echo "[BebaOS Security] Applying BASIC profile (Standard DAC + Firewall)..."
    systemctl enable --now nftables || true
    aa-complain /etc/apparmor.d/opt.beba-ai.beba_daemon 2>/dev/null || true
    ;;
  enhanced)
    echo "[BebaOS Security] Applying ENHANCED profile (AppArmor Enforce + Auditd + Sysctl)..."
    systemctl enable --now nftables apparmor auditd || true
    aa-enforce /etc/apparmor.d/opt.beba-ai.beba_daemon 2>/dev/null || true
    sysctl --system >/dev/null 2>&1 || true
    ;;
  maximum)
    echo "[BebaOS Security] Applying MAXIMUM profile (Astra-class Lockdown + Strict MAC)..."
    systemctl enable --now nftables apparmor auditd || true
    aa-enforce /etc/apparmor.d/* 2>/dev/null || true
    sysctl -w kernel.yama.ptrace_scope=3 2>/dev/null || true
    sysctl -w kernel.unprivileged_bpf_disabled=1 2>/dev/null || true
    if [ -w /sys/kernel/security/lockdown ]; then
      echo confidentiality > /sys/kernel/security/lockdown 2>/dev/null || true
    fi
    ;;
  *)
    echo "Usage: $0 {basic|enhanced|maximum}" >&2
    exit 1
    ;;
esac
