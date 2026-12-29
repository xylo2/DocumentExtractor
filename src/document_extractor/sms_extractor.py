# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur et inspecteur d'exports SMS/MMS XML (SMS Backup & Restore)."""

from collections import defaultdict
import datetime
import os
import re
from typing import Any, Callable, DefaultDict, Dict, List, Optional, Set, Tuple
import xml.etree.ElementTree as ET

ProgressCallback = Callable[[int, int], None]


class SmsXmlExtractor:
    """Analyse et extrait les messages SMS/MMS depuis des exports XML sécurisés."""

    def __init__(self, main_character_token: str = "{MAIN_CHARACTER}") -> None:
        """Initialise l'extracteur SMS avec le jeton de l'utilisateur principal."""
        self.main_character_token: str = main_character_token

    @staticmethod
    def validate_safe_xml(xml_path: str) -> None:
        """Bloque toute déclaration DOCTYPE/ENTITY (protection XXE)."""
        with open(xml_path, "rb") as f_head:
            head: bytes = f_head.read(4096).upper()
        if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
            raise ValueError("Déclaration DOCTYPE/ENTITY interdite dans le XML.")

    @staticmethod
    def normalize_phone(raw_phone: str) -> str:
        """Canonise un numéro français (0XXXXXXXXX) ou international."""
        cleaned: str = re.sub(r"[\s\u00a0\u202f.\-()]+", "", (raw_phone or "").strip())
        if cleaned.startswith("0033") and len(cleaned) == 13 and cleaned[4:].isdigit():
            return "0" + cleaned[4:]
        if cleaned.startswith("+33") and len(cleaned) == 12 and cleaned[3:].isdigit():
            return "0" + cleaned[3:]
        if cleaned.startswith("00") and len(cleaned) > 6 and cleaned[2:].isdigit():
            return "+" + cleaned[2:]
        return cleaned

    @classmethod
    def split_addresses(cls, raw_address: str) -> List[str]:
        """
        Découpe une liste d'adresses SMS séparées par ~, ; ou préfixe international.
        """
        prepared: str = re.sub(
            r"(?<!^)(?=\+[1-9]\d{7,}|00[1-9]\d{7,})", "~", (raw_address or "").strip()
        )
        nums: List[str] = []
        for part in re.split(r"[~;]+", prepared):
            num: str = cls.normalize_phone(part)
            if num and num not in nums:
                nums.append(num)
        return nums

    def inspect_sms_xml(self, xml_path: str) -> Dict[str, Dict[str, Any]]:
        """Compte les messages et résout les noms associés par numéro."""
        self.validate_safe_xml(xml_path)
        stats: Dict[str, Dict[str, Any]] = {}
        for _, elem in ET.iterparse(xml_path, events=("end",)):
            if elem.tag in ("sms", "mms"):
                raw_addr: str = str(elem.attrib.get("address") or "").strip()
                cname: str = str(elem.attrib.get("contact_name") or "").strip()
                for num in self.split_addresses(raw_addr):
                    entry = stats.setdefault(
                        num, {"phone": num, "name": "", "count": 0}
                    )
                    entry["count"] = int(entry["count"]) + 1
                    if not entry["name"] and cname and cname != "(Unknown)":
                        entry["name"] = cname
            elem.clear()
        return stats

    @staticmethod
    def _format_epoch_ms(raw_ts: str) -> Tuple[int, str, str]:
        """Convertit un timestamp millisecondes en (ts_ms, AAAA-MM, libellé)."""
        cleaned: str = raw_ts.strip()
        ts_ms: int = int(cleaned) if cleaned.isdigit() else 0
        if ts_ms <= 0:
            return 0, "Date_Inconnue", "Date inconnue"
        dt = datetime.datetime.fromtimestamp(ts_ms / 1000.0, tz=datetime.timezone.utc)
        return ts_ms, dt.strftime("%Y-%m"), dt.strftime("%Y-%m-%d %H:%M:%S")

    def _parse_sms_element(
        self,
        elem: ET.Element,
        allowed_phones: Optional[Dict[str, str]],
        discovered_phones: Set[str],
    ) -> Optional[Tuple[str, int, str]]:
        """Convertit un noeud XML sms/mms en (période, ts_ms, bloc) si autorisé."""
        matched: List[str] = []
        for num in self.split_addresses(elem.attrib.get("address", "")):
            discovered_phones.add(num)
            if allowed_phones is None:
                matched.append(num)
            elif num in allowed_phones and allowed_phones[num] not in matched:
                matched.append(allowed_phones[num])
        if not matched:
            return None
        ts_ms, period, dt_lbl = self._format_epoch_ms(elem.attrib.get("date", "0"))
        box: str = elem.attrib.get("type", elem.attrib.get("msg_box", "1"))
        who: str = ", ".join(matched)
        hdr: str = (
            f"[ENVOYÉ par {self.main_character_token} à {who}]"
            if box == "2"
            else f"[REÇU par {self.main_character_token} de {who}]"
        )
        body: str = (
            elem.attrib.get("body", "").strip()
            if elem.tag == "sms"
            else "\n".join(
                p.attrib.get("text", "").strip()
                for p in elem.iter("part")
                if p.attrib.get("ct") == "text/plain"
            ).strip()
        )
        if not body:
            return None
        return period, ts_ms, f"[{dt_lbl}] {hdr}\n{body}\n{'-' * 40}\n"

    def extract_sms_xml(
        self,
        xml_path: str,
        allowed_phones: Optional[Dict[str, str]],
        discovered_phones: Set[str],
        on_progress: Optional[ProgressCallback] = None,
    ) -> Tuple[Dict[str, str], List[str]]:
        """Extrait les SMS/MMS filtrés et regroupés par mois AAAA-MM."""
        by_month: DefaultDict[str, List[Tuple[int, str]]] = defaultdict(list)
        try:
            self.validate_safe_xml(xml_path)
            seen_cnt: int = 0
            for _, elem in ET.iterparse(xml_path, events=("end",)):
                if elem.tag in ("sms", "mms"):
                    seen_cnt += 1
                    if on_progress is not None and (
                        seen_cnt == 1 or seen_cnt % 150 == 0
                    ):
                        on_progress(seen_cnt, 0)
                    parsed = self._parse_sms_element(
                        elem, allowed_phones, discovered_phones
                    )
                    if parsed:
                        by_month[parsed[0]].append((parsed[1], parsed[2]))
                    elem.clear()
            result: Dict[str, str] = {}
            for per, rows in by_month.items():
                sorted_rows = sorted(rows, key=lambda item: next(iter(item)))
                result[per] = "".join(blk for _, blk in sorted_rows)
            return result, []
        except Exception as exc:
            return {}, [f"{os.path.basename(xml_path)} -> Erreur XML ({exc})"]
