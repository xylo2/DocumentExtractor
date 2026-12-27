# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur pour les discussions et réunions Microsoft Teams (.json / .vtt)."""

import os
import re
from typing import Any, Dict, List, Set, Tuple
from document_extractor.text_cleaning import TextCleaningUtils


class TeamsChatExtractor:
    """Extrait les exports JSON Teams et les transcriptions WebVTT (.vtt)."""

    @staticmethod
    def is_teams_vtt_file(file_path: str) -> bool:
        """Indique si un fichier .vtt est une transcription WebVTT Teams."""
        if not file_path or not os.path.isfile(file_path):
            return False
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_v:
                return "WEBVTT" in f_v.read(4096).upper()
        except OSError:
            return False

    @staticmethod
    def is_teams_json_payload(payload: Any) -> bool:
        """Détecte un export JSON Microsoft Teams."""
        keys = {
            "messageType",
            "messagetype",
            "createdDateTime",
            "originalarrivaltime",
            "imdisplayname",
        }
        if isinstance(payload, dict):
            if isinstance(payload.get("conversations"), list):
                return True
            msgs = payload.get("messages")
            return isinstance(msgs, list) and any(
                isinstance(m, dict) and bool(keys & set(m.keys())) for m in msgs[:5]
            )
        if isinstance(payload, list):
            return any(
                isinstance(m, dict) and bool(keys & set(m.keys())) for m in payload[:5]
            )
        return False

    @staticmethod
    def extract_teams_vtt(file_path: str) -> Tuple[str, str]:
        """Extrait une transcription WebVTT et retourne (texte, période)."""
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f_in:
            content: str = f_in.read()
        base_name: str = os.path.basename(file_path)
        period: str = TextCleaningUtils.resolve_period(content, base_name, file_path)
        lines: List[str] = []
        cur_ts: str = ""
        for raw in content.splitlines():
            ln: str = raw.strip()
            if not ln or ln == "WEBVTT" or ln.isdigit():
                continue
            if "-->" in ln:
                start_raw, _ = ln.split("-->", 1)
                cur_ts = next(iter(start_raw.strip().split(".")), "")
                continue
            m_v = re.match(r"^<v\s+([^>]+)>(.*?)(?:</v>)?$", ln)
            if m_v:
                spk, msg = (
                    m_v.group(1).strip(),
                    re.sub(r"<[^>]+>", "", m_v.group(2)).strip(),
                )
                lines.append(
                    f"[{cur_ts}] {spk} : {msg}" if cur_ts else f"{spk} : {msg}"
                )
        if not lines:
            return "", period
        hdr: str = (
            f"{'=' * 40}\nTRANSCRIPTION RÉUNION TEAMS : {base_name}\n{'-' * 40}\n"
        )
        return hdr + "\n".join(lines) + "\n", period

    @staticmethod
    def _extract_sender(msg: Dict[str, Any]) -> Tuple[str, str]:
        """Extrait (Nom, E-mail) d'un message Teams."""
        sender_obj = msg.get("from") or msg.get("sender")
        if isinstance(sender_obj, dict):
            user_obj = (
                sender_obj.get("user")
                if isinstance(sender_obj.get("user"), dict)
                else sender_obj
            )
            disp: str = str(
                user_obj.get("displayName") or user_obj.get("name") or ""
            ).strip()
            mail: str = str(
                user_obj.get("email") or user_obj.get("userPrincipalName") or ""
            ).strip()
            if disp or mail:
                return disp or mail, mail
        disp_d: str = str(
            msg.get("imdisplayname") or msg.get("displayName") or ""
        ).strip()
        mail_d: str = str(msg.get("email") or "").strip()
        if not mail_d and isinstance(sender_obj, str) and "@" in sender_obj:
            m_e = TextCleaningUtils.REGEX_EMAIL.search(sender_obj)
            if m_e:
                mail_d = m_e.group(0)
        return disp_d or mail_d or "Utilisateur Teams", mail_d

    @staticmethod
    def _collect_conversations(
        payload: Any, base_title: str
    ) -> Tuple[str, List[List[Any]]]:
        """Normalise les listes de messages et le titre d'un JSON Teams."""
        conv_title: str = base_title
        convs: List[List[Any]] = []
        if isinstance(payload, dict) and isinstance(payload.get("conversations"), list):
            for conv in payload["conversations"]:
                if isinstance(conv, dict):
                    conv_title = str(
                        conv.get("displayName") or conv.get("id") or base_title
                    )
                    msgs = conv.get("MessageList") or conv.get("messages") or []
                    if isinstance(msgs, list):
                        convs.append(msgs)
        elif isinstance(payload, dict) and isinstance(payload.get("messages"), list):
            convs.append(payload["messages"])
        elif isinstance(payload, list):
            convs.append(payload)
        return conv_title, convs

    def extract_teams_json(
        self, file_path: str, payload: Any, discovered_emails: Set[str]
    ) -> Dict[str, str]:
        """Extrait les discussions d'un export JSON Teams par mois AAAA-MM."""
        buckets: Dict[str, List[str]] = {}
        base_title, _ = os.path.splitext(os.path.basename(file_path))
        conv_title, convs = self._collect_conversations(payload, base_title)
        for msgs in convs:
            for msg in msgs:
                if not isinstance(msg, dict):
                    continue
                mtype: str = str(
                    msg.get("messageType") or msg.get("messagetype") or "message"
                ).lower()
                if mtype not in {"message", "richtext/html", "text"}:
                    continue
                raw_ts: str = str(
                    msg.get("createdDateTime") or msg.get("originalarrivaltime") or ""
                )
                period: str = TextCleaningUtils.detect_period(raw_ts) or "Date_Inconnue"
                sender, mail = self._extract_sender(msg)
                if mail and "@" in mail:
                    discovered_emails.add(mail.lower())
                body: str = TextCleaningUtils.html_to_plain_text(
                    str(msg.get("content") or "")
                )
                props = msg.get("properties")
                files_str: str = (
                    str(props.get("files") or "") if isinstance(props, dict) else ""
                )
                if not body and not files_str:
                    continue
                lbl: str = (
                    f"{sender} ({mail})"
                    if mail and mail.lower() not in sender.lower()
                    else sender
                )
                extra: str = (
                    f"\n[Pièce(s) jointe(s) : {files_str}]" if files_str else ""
                )
                buckets.setdefault(period, []).append(
                    f"[{raw_ts}] DE : {lbl}\n{body}{extra}\n{'-' * 40}"
                )
        return {
            per: f"{'=' * 40}\nMICROSOFT TEAMS : {conv_title}\n{'-' * 40}\n"
            + "\n".join(rows)
            + "\n"
            for per, rows in sorted(buckets.items())
        }
