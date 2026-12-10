"""CLI entrypoint for Be Ba AI Daemon & HUD."""

from __future__ import annotations

import argparse
import logging

from beba_ai.config import BebaConfig
from beba_ai.core.brain import BeBaBrain
from beba_ai.io.hud_server import run_hud_server


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [BE-BA] %(levelname)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Be Ba AI Guardian (BebaOS)")
    parser.add_argument("--interactive", action="store_true", help="Interactive CLI mode")
    parser.add_argument("--hud", action="store_true", help="Start JARVIS-style HUD server")
    parser.add_argument("--status", action="store_true", help="Print I/O port status and exit")
    parser.add_argument("--lang", default=None, help="Locale override (en_US, vi_VN)")
    parser.add_argument("--model", default=None, help="Ollama model name")
    args = parser.parse_args()

    cfg = BebaConfig.load(language_override=args.lang, model_override=args.model)
    brain = BeBaBrain(config=cfg)

    if args.status:
        print(brain.status_summary())
    elif args.hud:
        run_hud_server(brain)
    elif args.interactive:
        brain.run_interactive()
    else:
        brain.run_daemon()


if __name__ == "__main__":
    main()
