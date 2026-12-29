# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""
Extracteur unifié des messageries (WhatsApp, Google Chat, Messenger, Signal, Telegram).
"""

import csv
import datetime
import json
import os
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


class MultiPlatformChatExtractor:
    """Inspecte et extrait les conversations multi-plateformes par mois."""

    RE_WHATSAPP = re.compile(
        r"^[\u200e\u200f\ufeff\s]*\[?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})[, àa\s]+"
        r"(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*(?:-|\u2013|:)?\s*([^:]{1,60}):\s*(.*)$"
    )
    CONTACT_HINTS: Tuple[str, ...] = (
        "first name",
        "last name",
        "given name",
        "family name",
        "prenom",
        "nom",
        "phone",
        "telephone",
        "mobile",
        "mail",
        "courriel",
    )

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
            hits: int = 0
            for raw_col in cols:
                norm_c: str = TextCleaningUtils.normalize_word(raw_col)
                if norm_c and any(h in norm_c for h in cls.CONTACT_HINTS):
                    hits += 1
            return hits >= 2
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
    def _resolve_json_header(file_path: str, payload: Any) -> str:
        """
        Construit l'en-tête normalisé (GOOGLE CHAT / MESSENGER / SIGNAL) d'un JSON.
        """
        low_p: str = file_path.replace("\\", "/").lower()
        stem, _ = os.path.splitext(os.path.basename(file_path))
        raw_t: str = (
            str(payload.get("name") or payload.get("title") or "").strip()
            if isinstance(payload, dict)
            else ""
        )
        if not raw_t:
            grp_p: str = os.path.join(os.path.dirname(file_path), "group_info.json")
            if os.path.isfile(grp_p):
                try:
                    with open(grp_p, "r", encoding="utf-8", errors="ignore") as f_g:
                        g_data = json.load(f_g)
                    if isinstance(g_data, dict):
                        raw_t = str(
                            g_data.get("name") or g_data.get("title") or ""
                        ).strip()
                except Exception:
                    pass
        title: str = raw_t or stem
        if "google chat" in low_p or (
            isinstance(payload, dict)
            and payload.get("messages")
            and isinstance(next(iter(payload["messages"]), None), dict)
            and "creator" in next(iter(payload["messages"]), {})
        ):
            return f"GOOGLE CHAT : {title}\n"
        if "signal" in low_p:
            return f"SIGNAL : {title}\n"
        if (
            "messenger" in low_p
            or "facebook" in low_p
            or (isinstance(payload, dict) and "participants" in payload)
        ):
            return f"MESSENGER : {title}\n"
        return f"MESSAGERIE JSON : {title}\n"

    @staticmethod
    def _iter_json_messages(payload: Any) -> List[Tuple[str, str, Any]]:
        """Normalise les messages JSON (Google Chat, Messenger, Signal, Telegram)."""
        items: List[Any] = payload if isinstance(payload, list) else []
        if isinstance(payload, dict):
            for key in ("messages", "Messages", "items"):
                if isinstance(payload.get(key), list):
                    items = payload[key]
                    break
        rows: List[Tuple[str, str, Any]] = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            sender: str = str(
                entry.get("sender_name")
                or entry.get("from")
                or entry.get("sourceName")
                or entry.get("author")
                or ""
            )
            if not sender and isinstance(entry.get("creator"), dict):
                sender = str(
                    entry["creator"].get("name") or entry["creator"].get("email") or ""
                )
            raw_body: Any = (
                entry.get("text") or entry.get("content") or entry.get("body") or ""
            )
            if isinstance(raw_body, list):
                raw_body = "".join(
                    p.get("text", "") if isinstance(p, dict) else str(p)
                    for p in raw_body
                )
            body: str = str(raw_body).strip()
            atts = [
                str(a.get("original_name") or a.get("name") or "").strip()
                for a in entry.get("attached_files", [])
                if isinstance(a, dict)
            ]
            atts = [a for a in atts if a]
            if atts:
                body = f"{body} [Pièce(s) jointe(s) : {', '.join(atts)}]".strip()
            ts: Any = (
                entry.get("timestamp_ms")
                or entry.get("created_date")
                or entry.get("date")
                or entry.get("timestamp")
            )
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
        senders_seen: List[str] = []
        for raw_ln in raw_text.splitlines():
            clean_l: str = (
                raw_ln.replace("\u202f", " ")
                .replace("\xa0", " ")
                .lstrip("\u200e\u200f\ufeff")
                .strip()
            )
            m = self.RE_WHATSAPP.match(clean_l)
            if m:
                d_s, t_s, sender, body = m.groups()
                s_clean: str = sender.strip()
                cur_period = TextCleaningUtils.detect_period(d_s) or cur_period
                cur_ok = self._is_sender_allowed(s_clean, allowed_names)
                if cur_ok:
                    if s_clean and s_clean not in senders_seen:
                        senders_seen.append(s_clean)
                    buckets.setdefault(cur_period, []).append(
                        f"[{d_s} {t_s}] {s_clean} : {body.strip()}"
                    )
            elif clean_l and cur_ok:
                buckets.setdefault(cur_period, []).append(clean_l)
        stem, _ = os.path.splitext(os.path.basename(file_path))
        m_t = re.search(r"(?:avec|with)\s+(.+)$", stem, re.I)
        title: str = (
            m_t.group(1).strip() if m_t else (", ".join(senders_seen[:2]) or stem)
        )
        return {
            p: f"WHATSAPP : {title}\n" + "\n".join(lns)
            for p, lns in buckets.items()
            if lns
        }

    def extract_json_chat(
        self,
        file_path: str,
        payload: Any,
        allowed_names: Optional[Set[str]] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Dict[str, str]:
        """Extrait une discussion JSON (Google Chat, Messenger, Signal, Telegram)."""
        buckets: Dict[str, List[str]] = {}
        rows = self._iter_json_messages(payload)
        total_rows: int = len(rows)
        for idx, (sender, body, ts) in enumerate(rows, start=1):
            if on_progress is not None and (idx == 1 or idx % 150 == 0):
                on_progress(idx, total_rows)
            if not self._is_sender_allowed(sender, allowed_names):
                continue
            period: str = self._ts_to_period(ts)
            buckets.setdefault(period, []).append(f"[{ts}] {sender.strip()} : {body}")
        hdr: str = self._resolve_json_header(file_path, payload)
        return {p: hdr + "\n".join(lns) for p, lns in buckets.items() if lns}
