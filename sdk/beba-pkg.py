#!/usr/bin/env python3
"""BebaOS Native App Bundle Packager & Validator (.bebaapp)."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def validate_bundle(bundle_dir: Path) -> bool:
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"Missing manifest.json in {bundle_dir}", file=sys.stderr)
        return False
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    required = ("name", "version", "entrypoint", "sandbox")
    missing = [k for k in required if k not in data]
    if missing:
        print(f"Invalid manifest, missing: {missing}", file=sys.stderr)
        return False
    print(f"Valid .bebaapp bundle: {data['name']} v{data['version']}")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: beba-pkg.py <bundle_dir>")
        sys.exit(1)
    sys.exit(0 if validate_bundle(Path(sys.argv[1])) else 1)
