# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Inspection de métadonnées et extraction HTML pour messageries."""

from html import unescape
import json
import os
import re
from typing import Any, Dict, List, Optional
from document_extractor.text_cleaning import TextCleaningUtils


class ChatFileInspector:
    """Identifie la plateforme, le titre, les participants et le volume."""

    RE_HTML_TAG = re.compile(r"<[^>]+>")
    RE_WA = re.compile(
        r"^[\u200e\u200f\ufeff\s]*\[?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})[, àa\s]+"
        r"(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap]\.?[Mm]\.?)?)\]?\s*"
        r"(?:-|\u2013|:)?\s*([^:]{1,60}):\s*(.*)$"
    )

    @staticmethod
    def is_messenger_html(file_path: str, sample: str) -> bool:
        """Détecte un export HTML Facebook Messenger."""
        low_p: str = file_path.replace("\\", "/").lower()
        low_h: str = sample.lower()
        hints = ("/messages/inbox/", "/messenger/inbox/", "/archived_threads/", "/your_facebook_activity/messages/")
        if any(k in low_p for k in hints):
            return True
        if any(k in low_h for k in ("pam _3-95", "_3-95", "_a6-g", "_a6-p")):
            return True
        return ("facebook" in low_h or "messenger" in low_h) and "messages" in low_h

    @classmethod
    def extract_messenger_html(cls, file_path: str, raw_html: str) -> Dict[str, str]:
        """Extrait un fil HTML Facebook Messenger par mois AAAA-MM."""
        cleaned: str = re.sub(r"<(script|style|head)[^>]*>.*?</\1>", "", raw_html, flags=re.I | re.S)
        stem, _ = os.path.splitext(os.path.basename(file_path))
        m_t = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
        title: str = unescape(cls.RE_HTML_TAG.sub("", m_t.group(1))).strip() if m_t else stem
        blocks = re.split(r"<(?:body|div|p|li|tr|h[1-4])\b[^>]*>|</(?:body|div|p|li|tr|h[1-4])>|<br\s*/?>", cleaned, flags=re.I)
        lines: List[str] = [ln for b in blocks if (ln := " ".join(unescape(cls.RE_HTML_TAG.sub(" ", b)).split()).strip())]
        buckets: Dict[str, List[str]] = {}
        pending: List[str] = []
        cur_per: str = "Date_Inconnue"
        cur_sender: str = ""
        for line in lines:
            p_cand = TextCleaningUtils.detect_period(line)
            if p_cand:
                cur_per = p_cand
                if pending:
                    buckets.setdefault(cur_per, []).extend(pending)
                    pending.clear()
                if len(line) <= 75:
                    continue
            if len(line) <= 45 and not any(ch in line for ch in ".!?"):
                cur_sender = line
                continue
            prefix: str = f"{cur_sender} : " if cur_sender else ""
            (pending if cur_per == "Date_Inconnue" else buckets.setdefault(cur_per, [])).append(f"{prefix}{line}")
        if pending:
            buckets.setdefault(cur_per, []).extend(pending)
        return {p: f"MESSENGER : {title}\n" + "\n".join(rows) for p, rows in buckets.items() if rows}
    @classmethod
    def inspect_chat_file(cls, file_path: str) -> Optional[Dict[str, Any]]:
        """Retourne les métadonnées d'un export de messagerie ou None."""
        if not file_path or not os.path.isfile(file_path):
            return None
        fname: str = os.path.basename(file_path)
        low_fn: str = fname.lower()
        stem, ext_r = os.path.splitext(fname)
        ext: str = ext_r.lower()
        if fname.startswith(".") or low_fn in {"user_info.json", "group_info.json"}:
            return None
        parent_n: str = os.path.basename(os.path.dirname(file_path))
        title: str = parent_n if low_fn in {"messages.json", "message_1.json", "message_1.html", "_chat.txt"} and parent_n else stem
        participants: List[str] = []

        def _add_p(val: Any) -> None:
            """Ajoute un participant unique à la liste."""
            s: str = str(val or "").strip()
            if s and s not in participants:
                participants.append(s)

        if ext == ".vtt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_v:
                txt_v: str = f_v.read(65536)
            if "WEBVTT" not in txt_v.upper():
                return None
            cnt_v: int = 0
            for ln in txt_v.splitlines():
                m_v = re.match(r"<v\s+([^>]+)>", ln.strip())
                if m_v:
                    _add_p(m_v.group(1))
                    cnt_v += 1
            return {"platform": "Microsoft Teams", "title": title, "participants": participants, "count": max(1, cnt_v)}
        if ext in {".html", ".htm"}:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_h:
                raw_h: str = f_h.read(65536)
            if not cls.is_messenger_html(file_path, raw_h):
                return None
            m_t = re.search(r"<title[^>]*>(.*?)</title>", raw_h, re.I | re.S)
            t_h: str = re.sub(r"<[^>]+>", "", m_t.group(1)).strip() if m_t else title
            return {"platform": "Messenger", "title": t_h or title, "participants": [], "count": 1}
        if ext in {".txt", ".md", ".csv", ".log"}:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_t:
                lines_t: List[str] = f_t.read(32768).splitlines()
            cnt_w: int = 0
            for ln in lines_t:
                m_w = cls.RE_WA.match(ln.replace("\u202f", " ").replace("\xa0", " ").strip())
                if m_w:
                    _add_p(m_w.group(3))
                    cnt_w += 1
            m_wa_t = re.search(r"(?:avec|with)\s+(.+)$", title, re.I)
            wa_title: str = m_wa_t.group(1).strip() if m_wa_t else title
            return {"platform": "WhatsApp", "title": wa_title, "participants": participants, "count": cnt_w} if cnt_w else None
        if ext != ".json":
            return None
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_j:
                data = json.load(f_j)
        except Exception:
            return None
        if not isinstance(data, (dict, list)):
            return None
        plat: str = "Messagerie"
        if isinstance(data, dict):
            title = str(data.get("channelName") or data.get("displayName") or data.get("name") or data.get("title") or title)
            for p_it in data.get("participants", []) if isinstance(data.get("participants"), list) else []:
                _add_p(p_it.get("name") if isinstance(p_it, dict) else p_it)
            if isinstance(data.get("guild"), dict) or isinstance(data.get("channel"), dict):
                plat = "Discord"
            elif data.get("type") in {"personal_chat", "private_group", "private_supergroup"}:
                plat = "Telegram"
            elif isinstance(data.get("conversations"), list):
                plat = "Microsoft Teams"
        msgs = data.get("messages", []) if isinstance(data, dict) else data
        if not isinstance(msgs, list) or not msgs:
            return None
        for m in msgs[:200]:
            if isinstance(m, dict):
                raw_c = m.get("creator") or m.get("sender_name") or m.get("from") or m.get("author") or m.get("sourceName") or m.get("sender")
                if isinstance(raw_c, dict):
                    u = raw_c.get("user") if isinstance(raw_c.get("user"), dict) else raw_c
                    _add_p(u.get("displayName") or u.get("name") or u.get("email"))
                elif raw_c:
                    _add_p(raw_c)
        return {"platform": plat, "title": title, "participants": participants, "count": len(msgs)}
