# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur unifié des messageries (WhatsApp, Google Chat, Messenger, Signal, Telegram)."""

import csv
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
    CONTACT_HEADERS: Set[str] = {
        "first name", "last name", "given name", "family name", "full name",
        "prenom", "nom", "phone", "telephone", "mobile", "e-mail", "email",
    }

    @classmethod
    def is_whatsapp_text(cls, sample: str) -> bool:
        """Détecte un export texte WhatsApp."""
        for line in sample.splitlines()[:40]:
            cleaned: str = line.replace("\u202f", " ").replace("\xa0", " ").strip()
            if cls.RE_WHATSAPP.match(cleaned):
                return True
        return False

    @classmethod
    def is_contact_catalog(cls, file_path: str) -> bool:
        """Détecte si un .csv ou .vcf est un carnet de contacts."""
        if not file_path or not os.path.isfile(file_path):
            return False
        ext: str = os.path.splitext(file_path)[-1].lower()
        if ext == ".vcf":
            return True
        if ext != ".csv":
            return False
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_c:
                first_line: str = f_c.readline()
            delim: str = ";" if first_line.count(";") > first_line.count(",") else ","
            cols = next(csv.reader([first_line], delimiter=delim), [])
            norm_cols = {TextCleaningUtils.normalize_word(c) for c in cols if c}
            return len(norm_cols & cls.CONTACT_HEADERS) >= 2
        except Exception:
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

    @staticmethod
    def _iter_json_messages(payload: Any) -> List[Tuple[str, str, Any]]:
        """Normalise les messages JSON (Google Chat, Messenger, Signal, Telegram)."""
        items: List[Any] = []
        if isinstance(payload, dict):
            for key in ("messages", "Messages", "items"):
                if isinstance(payload.get(key), list):
                    items = payload[key]
                    break
        elif isinstance(payload, list):
            items = payload
        rows: List[Tuple[str, str, Any]] = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            sender: str = str(entry.get("sender_name") or entry.get("from") or entry.get("author") or "")
            if not sender and isinstance(entry.get("creator"), dict):
                sender = str(entry["creator"].get("name") or entry["creator"].get("email") or "")
            if not sender and isinstance(entry.get("author"), dict):
                sender = str(entry["author"].get("name") or entry["author"].get("username") or "")
            raw_body: Any = entry.get("text") or entry.get("content") or entry.get("body") or ""
            if isinstance(raw_body, list):
                parts = [p.get("text", "") if isinstance(p, dict) else str(p) for p in raw_body]
                raw_body = "".join(parts)
            body: str = str(raw_body).strip()
            ts: Any = entry.get("timestamp_ms") or entry.get("created_date") or entry.get("date") or entry.get("timestamp")
            if body:
                rows.append((sender or "Inconnu", body, ts))
        return rows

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

    def extract_json_chat(
        self, file_path: str, payload: Any, allowed_names: Optional[Set[str]] = None
    ) -> Dict[str, str]:
        """Extrait une discussion JSON (Google Chat, Messenger, Signal, Telegram)."""
        buckets: Dict[str, List[str]] = {}
        for sender, body, ts in self._iter_json_messages(payload):
            if not self._is_sender_allowed(sender, allowed_names):
                continue
            period: str = self._ts_to_period(ts)
            buckets.setdefault(period, []).append(f"[{ts}] {sender.strip()} : {body}")
        stem, _ = os.path.splitext(os.path.basename(file_path))
        return {p: f"MESSAGERIE JSON : {stem}\n" + "\n".join(lns) for p, lns in buckets.items() if lns}
