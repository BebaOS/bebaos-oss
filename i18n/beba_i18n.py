"""
BebaOS Standard i18n Framework.
Supports GNU gettext (.mo) with JSON catalog fallback.
Default locale: en_US. Secondary locale: vi_VN.
"""

from __future__ import annotations

import gettext
import json
import os
from pathlib import Path
from typing import Dict, Optional

DEFAULT_LOCALE = "en_US"
SUPPORTED_LOCALES = ("en_US", "vi_VN")
DOMAIN = "bebaos"

_DEFAULT_LOCALES_DIR = Path(__file__).resolve().parent / "locales"


class Translator:
    """Thread-safe, extensible localization manager for BebaOS."""

    def __init__(
        self,
        locale: Optional[str] = None,
        locales_dir: Optional[Path] = None,
    ) -> None:
        self.locales_dir = Path(locales_dir) if locales_dir else _DEFAULT_LOCALES_DIR
        self._json_catalogs: Dict[str, Dict[str, str]] = {}
        self._gettext_trans: Optional[gettext.NullTranslations] = None
        self.locale = self._resolve_locale(locale)
        self.set_locale(self.locale)

    @staticmethod
    def _resolve_locale(requested: Optional[str]) -> str:
        raw = requested or os.environ.get("BEBA_LANG") or os.environ.get("LANG") or DEFAULT_LOCALE
        normalized = raw.split(".")[0].replace("-", "_")
        if normalized in SUPPORTED_LOCALES:
            return normalized
        lang_prefix = normalized.split("_")[0].lower()
        for supported in SUPPORTED_LOCALES:
            if supported.lower().startswith(lang_prefix):
                return supported
        return DEFAULT_LOCALE

    def set_locale(self, locale: str) -> str:
        resolved = self._resolve_locale(locale)
        self.locale = resolved

        # 1. Try GNU gettext (.mo)
        mo_path = self.locales_dir / resolved / "LC_MESSAGES" / f"{DOMAIN}.mo"
        if mo_path.exists():
            self._gettext_trans = gettext.translation(
                DOMAIN,
                localedir=str(self.locales_dir),
                languages=[resolved],
                fallback=True,
            )
        else:
            self._gettext_trans = None

        # 2. Load JSON catalog for fast lookup & fallback
        json_path = self.locales_dir / resolved / "LC_MESSAGES" / f"{DOMAIN}.json"
        if json_path.exists():
            self._json_catalogs[resolved] = json.loads(json_path.read_text(encoding="utf-8"))
        elif DEFAULT_LOCALE not in self._json_catalogs:
            default_json = self.locales_dir / DEFAULT_LOCALE / "LC_MESSAGES" / f"{DOMAIN}.json"
            if default_json.exists():
                self._json_catalogs[DEFAULT_LOCALE] = json.loads(
                    default_json.read_text(encoding="utf-8")
                )
        return self.locale

    def t(self, key: str, **kwargs: object) -> str:
        """Translate a message key with optional format arguments."""
        template: Optional[str] = None

        catalog = self._json_catalogs.get(self.locale, {})
        if key in catalog:
            template = catalog[key]
        elif self._gettext_trans is not None:
            translated = self._gettext_trans.gettext(key)
            if translated != key:
                template = translated

        if template is None:
            fallback_catalog = self._json_catalogs.get(DEFAULT_LOCALE, {})
            template = fallback_catalog.get(key, key)

        if kwargs:
            try:
                return template.format(**kwargs)
            except (KeyError, ValueError):
                return template
        return template
