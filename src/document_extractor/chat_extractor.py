# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur unifié des messageries (WhatsApp, Google Chat, Messenger, Signal)."""

import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from document_extractor.text_cleaning import TextCleaningUtils


class MultiPlatformChatExtractor:
    """Inspecte et extrait les conversations multi-plateformes par mois."""

    RE_WHATSAPP = re.compile(
        r"^[\u200e\u200f\ufeff\s]*\[?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})[, àa\s]+"
        r"(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*(?:-|\u2013|:)?\s*([^:]{1,60}):\s*(.*)$"
    )

    @classmethod
    def is_whatsapp_text(cls, sample: str) -> bool:
        """Détecte un export texte WhatsApp."""
        for line in sample.splitlines()[:40]:
            cleaned: str = line.replace("\u202f", " ").replace("\xa0", " ").strip()
            if cls.RE_WHATSAPP.match(cleaned):
                return True
        return False

    @staticmethod
    def _is_sender_allowed(sender: str, allowed_names: Optional[Set[str]]) -> bool:
        """Vérifie si l'expéditeur est autorisé par la liste blanche."""
        if allowed_names is None:
            return True
        norm: str = TextCleaningUtils.normalize_word(sender)
        return bool(norm) and norm in allowed_names

    @staticmethod
    def _ts_to_period(raw_ts: Any) -> str:
        """Convertit un timestamp numérique ou texte en AAAA-MM."""
        if isinstance(raw_ts, (int, float)):
            val: float = float(raw_ts) / (1000.0 if raw_ts > 1e11 else 1.0)
            dt = datetime.datetime.fromtimestamp(val, tz=datetime.timezone.utc)
            return dt.strftime("%Y-%m")
        return TextCleaningUtils.detect_period(str(raw_ts or "")) or "Date_Inconnue"

    def extract_whatsapp_text(
        self, file_path: str, raw_text: str, allowed_names: Optional[Set[str]] = None
    ) -> Dict[str, str]:
        """Extrait un export WhatsApp .txt par mois AAAA-MM."""
        buckets: Dict[str, List[str]] = {}
        cur_period: str = "Date_Inconnue"
        cur_ok: bool = True
        for raw_ln in raw_text.splitlines():
            clean_l: str = raw_ln.replace("\u202f", " ").replace("\xa0", " ").strip()
            m = self.RE_WHATSAPP.match(clean_l)
            if m:
                d_s, t_s, sender, body = m.groups()
                cur_period = TextCleaningUtils.detect_period(d_s) or cur_period
                cur_ok = self._is_sender_allowed(sender, allowed_names)
                if cur_ok:
                    buckets.setdefault(cur_period, []).append(f"[{d_s} {t_s}] {sender.strip()} : {body.strip()}")
            elif clean_l and cur_ok:
                buckets.setdefault(cur_period, []).append(clean_l)
        stem, _ = os.path.splitext(os.path.basename(file_path))
        return {p: f"WHATSAPP : {stem}\n" + "\n".join(lns) for p, lns in buckets.items() if lns}
