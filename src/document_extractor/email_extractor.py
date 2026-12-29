# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur de courriels (.eml, .mbox, .msg, .pst, .ost) et pièces jointes PDF."""

from collections import defaultdict
import email
from email.header import decode_header
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
import mailbox
import os
import re
from typing import Any, Callable, DefaultDict, Dict, List, Optional, Set, Tuple
from document_extractor.email_inspector import EmailArchiveInspector
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


class EmailArchiveExtractor:
    """Extrait les courriels standards et Outlook ainsi que leurs PDF joints."""

    def __init__(self, office_extractor: OfficeAndDocumentExtractor) -> None:
        """Initialise l'extracteur avec le moteur PDF pour les pièces jointes."""
        self.office_extractor: OfficeAndDocumentExtractor = office_extractor

    @staticmethod
    def decode_mime_header(raw_val: Optional[str]) -> str:
        """Décode un en-tête MIME RFC 2047 avec repli CP1252/Latin-1."""
        if not raw_val:
            return ""
        parts: List[str] = []
        for chunk, enc in decode_header(raw_val):
            if isinstance(chunk, bytes):
                parts.append(TextCleaningUtils.decode_bytes_smart(chunk, enc))
            else:
                parts.append(str(chunk))
        return TextCleaningUtils.clean_text("".join(parts))

    @staticmethod
    def _extract_body(msg: Message) -> str:
        """Extrait le corps texte ou HTML converti d'un message MIME."""
        plain_parts: List[str] = []
        html_parts: List[str] = []
        parts = msg.walk() if msg.is_multipart() else (msg,)
        for part in parts:
            if "attachment" in str(part.get("Content-Disposition") or "").lower():
                continue
            ctype: str = part.get_content_type()
            if ctype in ("text/plain", "text/html"):
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    txt = TextCleaningUtils.decode_bytes_smart(
                        payload, part.get_content_charset()
                    )
                    (plain_parts if ctype == "text/plain" else html_parts).append(txt)
        if plain_parts:
            return TextCleaningUtils.clean_text("\n".join(plain_parts))
        return (
            TextCleaningUtils.html_to_plain_text("\n".join(html_parts))
            if html_parts
            else ""
        )

    def _extract_pdf_attachments(self, msg: Message, label: str) -> List[str]:
        """Extrait le texte des pièces jointes PDF d'un courriel MIME."""
        out: List[str] = []
        if not msg.is_multipart():
            return out
        for part in msg.walk():
            fname: str = self.decode_mime_header(part.get_filename())
            if part.get_content_type() == "application/pdf" or fname.lower().endswith(
                ".pdf"
            ):
                raw = part.get_payload(decode=True)
                if isinstance(raw, bytes) and raw:
                    safe: str = re.sub(r'[\r\n<>:"/\\|?*]', "_", fname).strip()
                    txt, err = self.office_extractor.extract_pdf(
                        raw, safe or f"pj_{label}.pdf", is_stream=True
                    )
                    if txt and not err:
                        out.append(txt)
        return out

    def _format_mime_message(
        self,
        msg: Message,
        fname: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> Optional[Tuple[str, str]]:
        """Formate un message MIME en (période, bloc) s'il passe les filtres."""
        subj: str = self.decode_mime_header(msg.get("Subject")) or "(Sans objet)"
        if allowed_subjects is not None:
            norm_s: str = TextCleaningUtils.normalize_word(
                EmailArchiveInspector.normalize_subject(subj)
            )
            if norm_s not in allowed_subjects:
                return None
        msg_mails: Set[str] = set()
        hdrs: List[str] = []
        for h_key in ("From", "To", "Cc"):
            raw_h: str = self.decode_mime_header(msg.get(h_key))
            if raw_h:
                hdrs.append(f"{h_key.upper()} : {raw_h}")
                for _, addr in getaddresses([raw_h]):
                    low_m: str = addr.strip().lower()
                    if "@" in low_m:
                        msg_mails.add(low_m)
                        discovered_emails.add(low_m)
        if allowed_emails and msg_mails and not (msg_mails & allowed_emails):
            return None
        raw_dt: str = self.decode_mime_header(msg.get("Date"))
        period, dt_lbl = "Date_Inconnue", (raw_dt or "Date inconnue")
        if raw_dt:
            try:
                dt = parsedate_to_datetime(raw_dt)
                period, dt_lbl = dt.strftime("%Y-%m"), dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                period = TextCleaningUtils.detect_period(raw_dt) or "Date_Inconnue"
        body: str = self._extract_body(msg)
        pdfs: List[str] = self._extract_pdf_attachments(msg, fname)
        if not body and not pdfs:
            return None
        att_s: str = ("\n" + "\n".join(pdfs)) if pdfs else ""
        hdr_s: str = ("\n".join(hdrs) + "\n") if hdrs else ""
        return (
            period,
            f"{'=' * 40}\nEMAIL : {fname}\nDATE : {dt_lbl}\nOBJET :"
            f" {subj}\n{hdr_s}{'-' * 40}\n{body}{att_s}\n\n",
        )

    def extract_eml_or_mbox(
        self,
        file_path: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Tuple[Dict[str, List[str]], Optional[str]]:
        """Extrait les messages d'un fichier .eml ou .mbox classés par mois AAAA-MM."""
        fname: str = os.path.basename(file_path)
        ext: str = os.path.splitext(fname)[-1].lower()
        if ext not in {".eml", ".mbox"}:
            return {}, f"Format non pris en charge : {ext}"
        by_month: DefaultDict[str, List[str]] = defaultdict(list)
        mbox_h: Optional[mailbox.mbox] = None
        try:
            if ext == ".eml":
                with open(file_path, "rb") as f_in:
                    msgs: Any = (email.message_from_binary_file(f_in),)
            else:
                mbox_h = mailbox.mbox(file_path)
                msgs = mbox_h
            for idx, msg in enumerate(msgs, start=1):
                if on_progress is not None and (idx == 1 or idx % 15 == 0):
                    on_progress(idx, 0)
                item = self._format_mime_message(
                    msg, fname, allowed_emails, discovered_emails, allowed_subjects
                )
                if item:
                    by_month[item[0]].append(item[1])
            return dict(by_month), None
        except Exception as exc:
            return {}, f"Erreur extraction courriel ({exc})"
        finally:
            if mbox_h is not None:
                mbox_h.close()
