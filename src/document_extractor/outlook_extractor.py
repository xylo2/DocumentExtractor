# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur pour archives et messages Outlook (.msg, .pst, .ost)."""

from collections import defaultdict
import os
import re
from typing import Any, DefaultDict, Dict, List, Optional, Set, Tuple
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.text_cleaning import TextCleaningUtils


class OutlookArchiveExtractor:
    """Extrait les courriels individuels .msg et archives .pst/.ost par mois."""

    def __init__(self, office_extractor: OfficeAndDocumentExtractor) -> None:
        """Initialise l'extracteur Outlook avec le moteur PDF pour les pièces jointes."""
        self.office_extractor: OfficeAndDocumentExtractor = office_extractor

    @staticmethod
    def _collect_emails(raw_line: str, target_set: Set[str], discovered: Set[str]) -> None:
        """Extrait les adresses e-mail d'un champ Outlook vers deux ensembles."""
        for m_e in TextCleaningUtils.REGEX_EMAIL.finditer(raw_line or ""):
            low: str = m_e.group(0).strip().lower()
            target_set.add(low)
            discovered.add(low)

    def extract_msg(
        self, file_path: str, allowed_emails: Optional[Set[str]], discovered_emails: Set[str]
    ) -> Tuple[Dict[str, List[str]], Optional[str]]:
        """Extrait un fichier Outlook .msg et ses pièces jointes PDF par mois AAAA-MM."""
        import extract_msg

        fname: str = os.path.basename(file_path)
        msg_obj: Optional[Any] = None
        try:
            msg_obj = extract_msg.Message(file_path)
            msg_mails: Set[str] = set()
            hdrs: List[str] = []
            for label, attr in (("FROM", "sender"), ("TO", "to"), ("CC", "cc")):
                val: str = str(getattr(msg_obj, attr, "") or "").strip()
                if val:
                    hdrs.append(f"{label} : {val}")
                    self._collect_emails(val, msg_mails, discovered_emails)
            if allowed_emails and msg_mails and not (msg_mails & allowed_emails):
                return {}, None
            subj: str = str(getattr(msg_obj, "subject", "") or "(Sans objet)").strip()
            raw_dt: str = str(getattr(msg_obj, "date", "") or "").strip()
            period: str = TextCleaningUtils.detect_period(raw_dt) or "Date_Inconnue"
            body: str = str(getattr(msg_obj, "body", "") or "").strip()
            if not body:
                html_b = getattr(msg_obj, "htmlBody", None)
                if html_b:
                    txt_h = html_b.decode("utf-8", errors="ignore") if isinstance(html_b, bytes) else str(html_b)
                    body = TextCleaningUtils.html_to_plain_text(txt_h)
            pdfs: List[str] = []
            for att in getattr(msg_obj, "attachments", None) or []:
                att_name: str = str(getattr(att, "longFilename", "") or getattr(att, "shortFilename", "") or "")
                data = getattr(att, "data", None)
                if att_name.lower().endswith(".pdf") and isinstance(data, bytes) and data:
                    safe: str = re.sub(r'[\r\n<>:"/\\|?*]', "_", att_name).strip()
                    txt_p, err_p = self.office_extractor.extract_pdf(data, safe or "pj.pdf", is_stream=True)
                    if txt_p and not err_p:
                        pdfs.append(txt_p)
            if not body and not pdfs:
                return {}, None
            hdr_s: str = ("\n".join(hdrs) + "\n") if hdrs else ""
            att_s: str = ("\n" + "\n".join(pdfs)) if pdfs else ""
            block: str = f"{'=' * 40}\nEMAIL OUTLOOK : {fname}\nDATE : {raw_dt or 'Date inconnue'}\nOBJET : {subj}\n{hdr_s}{'-' * 40}\n{body}{att_s}\n\n"
            return {period: [block]}, None
        except Exception as exc:
            return {}, f"Erreur extraction MSG ({exc})"
        finally:
            if msg_obj is not None and hasattr(msg_obj, "close"):
                msg_obj.close()
    def _walk_pst_folder(
        self, folder: Any, fname: str, allowed_emails: Optional[Set[str]],
        discovered_emails: Set[str], by_month: DefaultDict[str, List[str]],
    ) -> None:
        """Parcourt récursivement les messages et sous-dossiers d'un PST/OST."""
        for idx in range(getattr(folder, "number_of_sub_messages", 0) or 0):
            try:
                msg = folder.get_sub_message(idx)
            except Exception:
                continue
            hdrs_raw: str = str(getattr(msg, "transport_headers", "") or "")
            sender_s: str = str(getattr(msg, "sender_name", "") or "").strip()
            subj: str = str(getattr(msg, "subject", "") or "(Sans objet)").strip()
            msg_mails: Set[str] = set()
            self._collect_emails(f"{hdrs_raw}\n{sender_s}", msg_mails, discovered_emails)
            if allowed_emails and msg_mails and not (msg_mails & allowed_emails):
                continue
            dt_obj = getattr(msg, "delivery_time", None) or getattr(msg, "creation_time", None)
            period: str = dt_obj.strftime("%Y-%m") if dt_obj else "Date_Inconnue"
            dt_lbl: str = dt_obj.strftime("%Y-%m-%d %H:%M:%S") if dt_obj else "Date inconnue"
            body: str = str(getattr(msg, "plain_text_body", "") or "").strip()
            if not body:
                html_raw = getattr(msg, "html_body", None)
                if html_raw:
                    txt_h = html_raw.decode("utf-8", errors="ignore") if isinstance(html_raw, bytes) else str(html_raw)
                    body = TextCleaningUtils.html_to_plain_text(txt_h)
            if body:
                from_ln: str = f"DE : {sender_s}\n" if sender_s else ""
                by_month[period].append(f"{'=' * 40}\nARCHIVE OUTLOOK : {fname}\nDATE : {dt_lbl}\nOBJET : {subj}\n{from_ln}{'-' * 40}\n{body}\n\n")

        for s_idx in range(getattr(folder, "number_of_sub_folders", 0) or 0):
            try:
                sub_f = folder.get_sub_folder(s_idx)
                self._walk_pst_folder(sub_f, fname, allowed_emails, discovered_emails, by_month)
            except Exception:
                continue

    def extract_pst_or_ost(
        self, file_path: str, allowed_emails: Optional[Set[str]], discovered_emails: Set[str]
    ) -> Tuple[Dict[str, List[str]], Optional[str]]:
        """Extrait l'ensemble des courriels d'une archive .pst ou .ost par mois."""
        import pypff

        fname: str = os.path.basename(file_path)
        by_month: DefaultDict[str, List[str]] = defaultdict(list)
        pst_file = pypff.file()
        try:
            pst_file.open(file_path)
            root = pst_file.get_root_folder()
            if root is not None:
                self._walk_pst_folder(root, fname, allowed_emails, discovered_emails, by_month)
            return dict(by_month), None
        except Exception as exc:
            return {}, f"Erreur extraction archive Outlook ({exc})"
        finally:
            try:
                pst_file.close()
            except Exception:
                pass
