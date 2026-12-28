# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur pour archives et messages Outlook (.msg, .pst, .ost)."""

from collections import defaultdict
import email.utils
import os
import re
from typing import Any, DefaultDict, Dict, List, Optional, Set, Tuple
from document_extractor.email_inspector import EmailArchiveInspector
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.text_cleaning import TextCleaningUtils


class OutlookArchiveExtractor:
    """Extrait les courriels individuels .msg et archives .pst/.ost par mois."""

    def __init__(self, office_extractor: OfficeAndDocumentExtractor) -> None:
        """
        Initialise l'extracteur Outlook avec le moteur PDF pour les pièces jointes.
        """
        self.office_extractor: OfficeAndDocumentExtractor = office_extractor

    @staticmethod
    def _collect_emails(
        raw_headers: List[str], target_set: Set[str], discovered: Set[str]
    ) -> None:
        """Extrait les adresses e-mail et noms d'affichage d'en-têtes Outlook."""
        for hdr in raw_headers:
            if not hdr:
                continue
            for disp_name, addr in email.utils.getaddresses([hdr]):
                low: str = addr.strip().lower()
                if "@" not in low:
                    continue
                target_set.add(low)
                clean_d: str = disp_name.strip()
                discovered.add(f"{low}|{clean_d}" if len(clean_d.split()) >= 2 else low)

    @staticmethod
    def _is_subject_allowed(subj: str, allowed_subjects: Optional[Set[str]]) -> bool:
        """Vérifie si l'objet normalisé appartient à la liste blanche."""
        if allowed_subjects is None:
            return True
        norm_s: str = TextCleaningUtils.normalize_word(
            EmailArchiveInspector.normalize_subject(subj)
        )
        return norm_s in allowed_subjects

    @staticmethod
    def _coerce_outlook_text(raw_val: Any) -> str:
        """Convertit bytes ou str Outlook en texte nettoyé sans perte d'accents."""
        if not raw_val:
            return ""
        if isinstance(raw_val, bytes):
            return TextCleaningUtils.clean_text(
                TextCleaningUtils.decode_bytes_smart(raw_val)
            )
        return TextCleaningUtils.clean_text(str(raw_val))

    @classmethod
    def _decode_html_or_text(cls, plain_val: Any, html_val: Any) -> str:
        """Retourne le texte brut ou convertit le corps HTML en repli."""
        body: str = cls._coerce_outlook_text(plain_val)
        if not body and html_val:
            raw_h: str = (
                TextCleaningUtils.decode_bytes_smart(html_val)
                if isinstance(html_val, bytes)
                else str(html_val)
            )
            body = TextCleaningUtils.html_to_plain_text(raw_h)
        return body

    def _extract_pdf_bytes(self, pdf_data: bytes, label: str) -> Optional[str]:
        """Extrait le texte d'une pièce jointe PDF en mémoire."""
        safe: str = re.sub(r'[\r\n<>:"/\\|?*]', "_", label).strip()
        txt, err = self.office_extractor.extract_pdf(
            pdf_data, safe or "piece_jointe_outlook.pdf", is_stream=True
        )
        return txt if (txt and not err) else None

    def _parse_msg_object(
        self,
        msg_obj: Any,
        fname: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> Optional[Tuple[str, str]]:
        """Formate un objet extract_msg.Message en (période, bloc texte)."""
        subj: str = (
            self._coerce_outlook_text(getattr(msg_obj, "subject", "")) or "(Sans objet)"
        )
        if not self._is_subject_allowed(subj, allowed_subjects):
            return None
        msg_mails: Set[str] = set()
        hdrs: List[str] = []
        for label, attr in (("FROM", "sender"), ("TO", "to"), ("CC", "cc")):
            val: str = self._coerce_outlook_text(getattr(msg_obj, attr, ""))
            if val:
                hdrs.append(f"{label} : {val}")
                self._collect_emails([val], msg_mails, discovered_emails)
        if allowed_emails and msg_mails and not (msg_mails & allowed_emails):
            return None
        raw_dt: str = str(getattr(msg_obj, "date", "") or "").strip()
        period: str = TextCleaningUtils.detect_period(raw_dt) or "Date_Inconnue"
        body: str = self._decode_html_or_text(
            getattr(msg_obj, "body", ""), getattr(msg_obj, "htmlBody", None)
        )
        pdfs: List[str] = []
        for att in getattr(msg_obj, "attachments", None) or []:
            att_n: str = str(
                getattr(att, "longFilename", "")
                or getattr(att, "shortFilename", "")
                or ""
            )
            data = getattr(att, "data", None)
            if att_n.lower().endswith(".pdf") and isinstance(data, bytes) and data:
                pt = self._extract_pdf_bytes(data, att_n)
                if pt:
                    pdfs.append(pt)
        if not body and not pdfs:
            return None
        hdr_s: str = ("\n".join(hdrs) + "\n") if hdrs else ""
        att_s: str = ("\n" + "\n".join(pdfs)) if pdfs else ""
        return (
            period,
            f"{'=' * 40}\nEMAIL OUTLOOK : {fname}\nDATE :"
            f" {raw_dt or 'Date inconnue'}\nOBJET :"
            f" {subj}\n{hdr_s}{'-' * 40}\n{body}{att_s}\n\n",
        )

    def extract_msg(
        self,
        file_path: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> Tuple[Dict[str, List[str]], Optional[str]]:
        """Extrait un fichier Outlook .msg et ses pièces jointes PDF par mois."""
        try:
            import extract_msg
        except ImportError:
            return {}, "Module 'extract-msg' requis"
        fname: str = os.path.basename(file_path)
        msg_obj: Optional[Any] = None
        try:
            msg_obj = extract_msg.Message(file_path)
            parsed = self._parse_msg_object(
                msg_obj, fname, allowed_emails, discovered_emails, allowed_subjects
            )
            return ({parsed[0]: [parsed[1]]} if parsed else {}), None
        except Exception as exc:
            return {}, f"Erreur extraction MSG ({exc})"
        finally:
            if msg_obj is not None and hasattr(msg_obj, "close"):
                msg_obj.close()

    @staticmethod
    def _format_pst_period(msg: Any) -> Tuple[str, str]:
        """Extrait (période AAAA-MM, date affichable) d'un message PST/OST."""
        dt_obj = getattr(msg, "delivery_time", None) or getattr(
            msg, "creation_time", None
        )
        if hasattr(dt_obj, "strftime"):
            return dt_obj.strftime("%Y-%m"), dt_obj.strftime("%Y-%m-%d %H:%M:%S")
        raw_dt: str = str(dt_obj or "")
        return (
            TextCleaningUtils.detect_period(raw_dt) or "Date_Inconnue",
            raw_dt or "Date inconnue",
        )

    def _extract_pst_pdfs(self, msg: Any) -> List[str]:
        """Extrait le texte des pièces jointes PDF d'un message PST/OST."""
        pdfs: List[str] = []
        for j in range(int(getattr(msg, "number_of_attachments", 0) or 0)):
            att = msg.get_attachment(j)
            fn: str = str(getattr(att, "name", "") or "")
            sz: int = int(getattr(att, "size", 0) or 0)
            if fn.lower().endswith(".pdf") and sz > 0 and hasattr(att, "read_buffer"):
                pt = self._extract_pdf_bytes(att.read_buffer(sz), fn)
                if pt:
                    pdfs.append(pt)
        return pdfs

    def _parse_pst_message(
        self,
        msg: Any,
        fname: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> Optional[Tuple[str, str]]:
        """Formate un message pypff PST/OST en (période, bloc texte)."""
        subj: str = (
            self._coerce_outlook_text(getattr(msg, "subject", "")) or "(Sans objet)"
        )
        if not self._is_subject_allowed(subj, allowed_subjects):
            return None
        hdrs_raw: str = self._coerce_outlook_text(getattr(msg, "transport_headers", ""))
        sender_s: str = self._coerce_outlook_text(getattr(msg, "sender_name", ""))
        msg_mails: Set[str] = set()
        self._collect_emails([sender_s, hdrs_raw], msg_mails, discovered_emails)
        if allowed_emails and msg_mails and not (msg_mails & allowed_emails):
            return None
        period, dt_lbl = self._format_pst_period(msg)
        body: str = self._decode_html_or_text(
            getattr(msg, "plain_text_body", ""), getattr(msg, "html_body", None)
        )
        pdfs: List[str] = self._extract_pst_pdfs(msg)
        if not body and not pdfs:
            return None
        from_ln: str = f"DE : {sender_s}\n" if sender_s else ""
        att_s: str = ("\n" + "\n".join(pdfs)) if pdfs else ""
        return (
            period,
            f"{'=' * 40}\nARCHIVE OUTLOOK : {fname}\nDATE : {dt_lbl}\nOBJET :"
            f" {subj}\n{from_ln}{'-' * 40}\n{body}{att_s}\n\n",
        )

    def _walk_pst_folder(
        self,
        folder: Any,
        fname: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        by_month: DefaultDict[str, List[str]],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> None:
        """Parcourt récursivement messages, pièces jointes PDF et sous-dossiers PST."""
        for idx in range(int(getattr(folder, "number_of_sub_messages", 0) or 0)):
            item = self._parse_pst_message(
                folder.get_sub_message(idx),
                fname,
                allowed_emails,
                discovered_emails,
                allowed_subjects,
            )
            if item:
                by_month[item[0]].append(item[1])
        for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
            self._walk_pst_folder(
                folder.get_sub_folder(s_idx),
                fname,
                allowed_emails,
                discovered_emails,
                by_month,
                allowed_subjects,
            )

    def extract_pst_or_ost(
        self,
        file_path: str,
        allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str],
        allowed_subjects: Optional[Set[str]] = None,
    ) -> Tuple[Dict[str, List[str]], Optional[str]]:
        """Extrait l'ensemble des courriels d'une archive .pst ou .ost par mois."""
        try:
            import pypff
        except ImportError:
            return {}, "Module 'libpff-python' requis"
        fname: str = os.path.basename(file_path)
        by_month: DefaultDict[str, List[str]] = defaultdict(list)
        pst_file = pypff.file()
        try:
            pst_file.open(file_path)
            root = pst_file.get_root_folder()
            if root is not None:
                self._walk_pst_folder(
                    root,
                    fname,
                    allowed_emails,
                    discovered_emails,
                    by_month,
                    allowed_subjects,
                )
            return dict(by_month), None
        except Exception as exc:
            return {}, f"Erreur extraction archive Outlook ({exc})"
        finally:
            try:
                pst_file.close()
            except Exception:
                pass
