"""
Unified Multi-Port I/O Abstraction Layer (HAL) for BebaOS.
Discovers and abstracts Network, Serial/UART, USB/HID, Audio, and Display/Wayland ports.
"""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

import psutil


@dataclass
class PortSnapshot:
    network_interfaces: List[str] = field(default_factory=list)
    serial_ports: List[str] = field(default_factory=list)
    usb_devices: List[str] = field(default_factory=list)
    audio_devices: List[str] = field(default_factory=list)
    wayland_display: str = ""

    def counts(self) -> Dict[str, int]:
        return {
            "net": len(self.network_interfaces),
            "serial": len(self.serial_ports),
            "usb": len(self.usb_devices),
            "audio": len(self.audio_devices),
        }


class PortManager:
    """Cross-subsystem I/O discovery and telemetry."""

    SERIAL_GLOBS = ("/dev/ttyUSB*", "/dev/ttyACM*", "/dev/ttyAMA*", "/dev/cu.*")

    def scan_ports(self) -> PortSnapshot:
        net_ifs = sorted(psutil.net_if_addrs().keys())

        serial_ports: List[str] = []
        for pattern in self.SERIAL_GLOBS:
            serial_ports.extend(sorted(glob.glob(pattern)))

        usb_devices: List[str] = []
        sys_usb = Path("/sys/bus/usb/devices")
        if sys_usb.exists():
            usb_devices = sorted(
                p.name for p in sys_usb.iterdir() if not p.name.startswith("usb") and ":" not in p.name
            )

        audio_devices: List[str] = []
        snd_dir = Path("/dev/snd")
        if snd_dir.exists():
            audio_devices = sorted(p.name for p in snd_dir.iterdir() if p.name.startswith("pcm"))

        return PortSnapshot(
            network_interfaces=net_ifs,
            serial_ports=serial_ports,
            usb_devices=usb_devices,
            audio_devices=audio_devices,
            wayland_display=os.environ.get("WAYLAND_DISPLAY", ""),
        )
