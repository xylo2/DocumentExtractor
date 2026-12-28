# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Utilitaires de nettoyage texte, dates et détection d'identifiants."""

import datetime
import html as html_lib
import os
import re
from typing import Dict, Optional
import unicodedata


class TextCleaningUtils:
    """Primitives autonomes de normalisation et détection de périodes."""

    MOJIBAKE_MAP: Dict[str, str] = {
        "Ã©": "é",
        "Ã¨": "è",
        "Ãª": "ê",
        "Ã«": "ë",
        "Ã ": "à",
        "Ã¢": "â",
        "Ã®": "î",
        "Ã¯": "ï",
        "Ã´": "ô",
        "Ã¹": "ù",
        "Ã»": "û",
        "Ã§": "ç",
        "Ã‰": "É",
        "Ã€": "À",
        "â€™": "'",
    }
    FRENCH_MONTHS: Dict[str, str] = {
        "janvier": "01",
        "janv": "01",
        "jan": "01",
        "fevrier": "02",
        "fevr": "02",
        "feb": "02",
        "mars": "03",
        "mar": "03",
        "avril": "04",
        "avr": "04",
        "apr": "04",
        "mai": "05",
        "may": "05",
        "juin": "06",
        "jun": "06",
        "juillet": "07",
        "juil": "07",
        "jul": "07",
        "aout": "08",
        "aug": "08",
        "septembre": "09",
        "sept": "09",
        "sep": "09",
        "octobre": "10",
        "oct": "10",
        "novembre": "11",
        "nov": "11",
        "decembre": "12",
        "dec": "12",
    }
    REGEX_EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
    REGEX_PHONE = re.compile(
        r"(?:\+33|0033)\s*[1-9](?:[\s.\-/,]*\d){8}"
        r"|0\s*[1-9](?:[\s.\-/,]*\d){8}"
        r"|(?:\+|00)(?!33\b)[1-9]\d{0,2}(?:[\s.\-()/,]*\d){6,12}"
    )

    @staticmethod
    def decode_bytes_smart(raw: bytes, preferred_encoding: Optional[str] = None) -> str:
        """Décode des octets avec repli UTF-8 -> CP1252 -> Latin-1 sans perte."""
        if not raw:
            return ""
        if raw.startswith(b"\xff\xfe"):
            return raw[2:].decode("utf-16-le", errors="replace")
        if raw.startswith(b"\xfe\xff"):
            return raw[2:].decode("utf-16-be", errors="replace")
        if b"\x00" in raw[:64] and len(raw) % 2 == 0:
            try:
                return raw.decode("utf-16-le")
            except UnicodeDecodeError:
                pass
        candidates = []
        if preferred_encoding:
            candidates.append(preferred_encoding)
        candidates.extend(["utf-8", "cp1252", "latin-1"])
        seen = set()
        for enc in candidates:
            low = enc.strip().lower()
            if not low or low in seen:
                continue
            seen.add(low)
            try:
                return raw.decode(low)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("cp1252", errors="replace")

    @classmethod
    def clean_text(cls, text: str) -> str:
        """Répare le mojibake et normalise les sauts de ligne."""
        if not text:
            return ""
        res: str = text
        for bad, good in cls.MOJIBAKE_MAP.items():
            res = res.replace(bad, good)
        res = res.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
        return re.sub(r"\n{4,}", "\n\n\n", res).strip()

    @staticmethod
    def normalize_word(word: str) -> str:
        """Normalise un mot en minuscules sans accents."""
        nfkd: str = unicodedata.normalize("NFKD", (word or "").strip().lower())
        asc: str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
        return re.sub(r"\s+", " ", re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", asc)).strip()

    @classmethod
    def detect_period(cls, text: str) -> Optional[str]:
        """Détecte une période AAAA-MM dans un texte ou nom de fichier."""
        sample: str = (text or "")[:4000]
        m_iso = re.search(r"(?<!\d)(20[0-3]\d|19\d{2})[/\-_.](0[1-9]|1[0-2])", sample)
        if m_iso:
            return f"{m_iso.group(1)}-{m_iso.group(2)}"
        m_fr = re.search(
            r"(?<!\d)\d{1,2}[/.\-](0?[1-9]|1[0-2])[/.\-](20[0-3]\d)", sample
        )
        if m_fr:
            return f"{m_fr.group(2)}-{int(m_fr.group(1)):02d}"
        norm: str = cls.normalize_word(sample)
        m_mo = re.search(
            r"\b(" + "|".join(cls.FRENCH_MONTHS) + r")\s+(20[0-3]\d)\b", norm
        )
        if m_mo:
            return f"{m_mo.group(2)}-{cls.FRENCH_MONTHS[m_mo.group(1)]}"
        m_cmp = re.search(
            r"(?<!\d)(20[0-3]\d)(0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d)", sample
        )
        return f"{m_cmp.group(1)}-{m_cmp.group(2)}" if m_cmp else None

    @classmethod
    def html_to_plain_text(cls, raw_html: str) -> str:
        """Convertit un fragment HTML en texte brut lisible."""
        txt: str = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html or "")
        txt = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|tr|h[1-6])>", "\n", txt)
        return cls.clean_text(html_lib.unescape(re.sub(r"<[^>]+>", " ", txt)))

    @classmethod
    def resolve_period(
        cls, content: str, filename: str = "", file_path: str = ""
    ) -> str:
        """Détermine la période AAAA-MM depuis le nom, le chemin, le texte ou mtime."""
        for cand in (filename, file_path, content):
            per = cls.detect_period(cand)
            if per:
                return per
        if file_path and os.path.exists(file_path):
            dt = datetime.datetime.fromtimestamp(os.path.getmtime(file_path))
            return f"{dt.year:04d}-{dt.month:02d}"
        return "Date_Inconnue"
