"""
Safe Config-Driven nftables Firewall Bridge.
"""

from __future__ import annotations

import ipaddress
import subprocess
from dataclasses import dataclass
from typing import Optional

from beba_ai.config import BebaConfig


@dataclass(frozen=True)
class FirewallResult:
    success: bool
    ip: str
    message_key: str


class NftablesBridge:
    """Manages dynamic IP blocklists in nftables."""

    def __init__(self, config: Optional[BebaConfig] = None, dry_run: Optional[bool] = None) -> None:
        self.config = config or BebaConfig.load()
        self.dry_run = self.config.dry_run_firewall if dry_run is None else dry_run

    @classmethod
    def validate_ip(cls, raw_ip: str) -> Optional[ipaddress.IPv4Address | ipaddress.IPv6Address]:
        try:
            addr = ipaddress.ip_address(raw_ip.strip())
            if addr.is_loopback or addr.is_unspecified:
                return None
            return addr
        except ValueError:
            return None

    def block_ip(self, raw_ip: str, timeout: Optional[str] = None) -> FirewallResult:
        addr = self.validate_ip(raw_ip)
        if addr is None:
            return FirewallResult(False, raw_ip, "fw.invalid_ip")

        set_name = self.config.firewall_set_v4 if addr.version == 4 else self.config.firewall_set_v6
        ttl = timeout or self.config.default_block_timeout
        cmd = [
            "nft",
            "add",
            "element",
            self.config.firewall_table_family,
            self.config.firewall_table_name,
            set_name,
            f"{{ {addr} timeout {ttl} }}",
        ]
        if self.dry_run:
            return FirewallResult(True, str(addr), "fw.ip_blocked")

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=5)
            return FirewallResult(True, str(addr), "fw.ip_blocked")
        except (subprocess.SubprocessError, FileNotFoundError):
            return FirewallResult(False, str(addr), "fw.invalid_ip")
