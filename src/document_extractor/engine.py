# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Façade publique DocumentExtractor orchestrant tous les formats."""

import json
import os
import threading
from typing import Any, Dict, FrozenSet, Optional, Set, Tuple
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.chat_inspector import ChatFileInspector
from document_extractor.config import ExtractorConfig
from document_extractor.email_extractor import EmailArchiveExtractor
from document_extractor.models import ExtractedDocument, ExtractionBatchResult
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.outlook_extractor import OutlookArchiveExtractor
from document_extractor.sms_extractor import SmsXmlExtractor
from document_extractor.teams_extractor import TeamsChatExtractor
from document_extractor.text_cleaning import TextCleaningUtils


class DocumentExtractor:
    """Façade unifiée d'extraction multi-formats (PDF/OCR, Office, Mails, SMS, Chats)."""

    SUPPORTED_EXTENSIONS: FrozenSet[str] = frozenset({
        ".pdf", ".docx", ".odt", ".rtf", ".xlsx", ".xls", ".pptx",
        ".html", ".htm", ".txt", ".md", ".csv", ".log", ".ics",
        ".xml", ".eml", ".mbox", ".msg", ".pst", ".ost", ".json", ".vtt",
    })

    def __init__(
        self,
        config: Optional[ExtractorConfig] = None,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        """Initialise les extracteurs spécialisés avec la configuration fournie."""
        self.config: ExtractorConfig = config or ExtractorConfig()
        self.stop_event: threading.Event = stop_event or threading.Event()
        self.office: OfficeAndDocumentExtractor = OfficeAndDocumentExtractor(
            enable_ocr=self.config.enable_ocr
        )
        self.emails: EmailArchiveExtractor = EmailArchiveExtractor(self.office)
        self.outlook: OutlookArchiveExtractor = OutlookArchiveExtractor(self.office)
        self.sms: SmsXmlExtractor = SmsXmlExtractor(
            main_character_token=self.config.main_character_token
        )
        self.chats: MultiPlatformChatExtractor = MultiPlatformChatExtractor()
        self.teams: TeamsChatExtractor = TeamsChatExtractor()
    @classmethod
    def is_supported_file(cls, file_path: str) -> bool:
        """Indique si l'extension du fichier est prise en charge."""
        if not file_path or not os.path.isfile(file_path):
            return False
        ext: str = os.path.splitext(file_path)[-1].lower()
        return ext in cls.SUPPORTED_EXTENSIONS

    @staticmethod
    def is_contact_catalog(file_path: str) -> bool:
        """Détecte si un .csv ou .vcf est un carnet de contacts."""
        return MultiPlatformChatExtractor.is_contact_catalog(file_path)

    @staticmethod
    def inspect_chat_file(file_path: str) -> Optional[Dict[str, Any]]:
        """Retourne les métadonnées d'un export de messagerie ou None."""
        return ChatFileInspector.inspect_chat_file(file_path)

    def inspect_sms_xml(self, xml_path: str) -> Dict[str, Dict[str, Any]]:
        """Retourne les statistiques par numéro d'un export SMS XML."""
        return self.sms.inspect_sms_xml(xml_path)

    def _collect_identifiers(self, text: str, res: ExtractionBatchResult) -> None:
        """Extrait les téléphones et e-mails présents dans un texte."""
        for m_p in TextCleaningUtils.REGEX_PHONE.finditer(text):
            norm_p: str = self.sms.normalize_phone(m_p.group(0))
            if norm_p:
                res.discovered_phones.add(norm_p)
        for m_e in TextCleaningUtils.REGEX_EMAIL.finditer(text):
            res.discovered_emails.add(m_e.group(0).strip().lower())

    def _is_chat_title_allowed(
        self, file_path: str, allowed_chat_titles: Optional[Set[str]]
    ) -> bool:
        """Vérifie si le titre de la conversation est autorisé."""
        if allowed_chat_titles is None:
            return True
        meta = ChatFileInspector.inspect_chat_file(file_path)
        if not meta:
            return True
        norm_t: str = TextCleaningUtils.normalize_word(str(meta.get("title") or ""))
        return norm_t in allowed_chat_titles
    def _extract_chat_json_or_vtt(
        self, file_path: str, fname: str, stem: str, ext: str,
        allowed_chat_names: Optional[Set[str]], allowed_chat_titles: Optional[Set[str]],
        res: ExtractionBatchResult,
    ) -> bool:
        """Extrait une conversation JSON ou une transcription WebVTT Teams."""
        if ext == ".json":
            if fname.lower() not in {"user_info.json", "group_info.json"} and self._is_chat_title_allowed(file_path, allowed_chat_titles):
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f_j:
                    payload = json.load(f_j)
                buckets = (
                    self.teams.extract_teams_json(file_path, payload, res.discovered_emails)
                    if self.teams.is_teams_json_payload(payload)
                    else self.chats.extract_json_chat(file_path, payload, allowed_chat_names)
                )
                for per, body in sorted(buckets.items()):
                    self._collect_identifiers(body, res)
                    res.documents.append(ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path))
            return True
        if ext == ".vtt" and self.teams.is_teams_vtt_file(file_path):
            if self._is_chat_title_allowed(file_path, allowed_chat_titles):
                vtt_txt, vtt_per = self.teams.extract_teams_vtt(file_path)
                if vtt_txt:
                    self._collect_identifiers(vtt_txt, res)
                    res.documents.append(ExtractedDocument(vtt_per, "Chats", f"chat_{stem}.txt", vtt_txt, file_path))
            return True
        return False

    def _extract_comm_file(
        self, file_path: str, fname: str, stem: str, ext: str,
        allowed_phones: Optional[Dict[str, str]], allowed_emails: Optional[Set[str]],
        allowed_chat_names: Optional[Set[str]], allowed_chat_titles: Optional[Set[str]],
        res: ExtractionBatchResult,
    ) -> bool:
        """Traite les formats structurés (XML SMS, e-mails, JSON/VTT messageries)."""
        if ext == ".xml":
            by_m, errs = self.sms.extract_sms_xml(file_path, allowed_phones, res.discovered_phones)
            res.warnings.extend(errs)
            for per, body in sorted(by_m.items()):
                res.documents.append(ExtractedDocument(per, "SMS", f"sms_{stem}.txt", body, file_path))
            return True
        if ext in {".eml", ".mbox", ".msg", ".pst", ".ost"}:
            by_m_e, err_e = (
                self.emails.extract_eml_or_mbox(file_path, allowed_emails, res.discovered_emails)
                if ext in {".eml", ".mbox"} else (
                    self.outlook.extract_msg(file_path, allowed_emails, res.discovered_emails)
                    if ext == ".msg" else self.outlook.extract_pst_or_ost(file_path, allowed_emails, res.discovered_emails)
                )
            )
            if err_e:
                res.warnings.append(err_e)
            for per, blocks in sorted(by_m_e.items()):
                res.documents.append(ExtractedDocument(per, "Emails", f"emails_{stem}.txt", "".join(blocks), file_path))
            return True
        return self._extract_chat_json_or_vtt(
            file_path, fname, stem, ext, allowed_chat_names, allowed_chat_titles, res
        )

    def extract_file(
        self, file_path: str, allowed_phones: Optional[Dict[str, str]] = None,
        allowed_emails: Optional[Set[str]] = None, allowed_chat_names: Optional[Set[str]] = None,
        allowed_chat_titles: Optional[Set[str]] = None,
    ) -> ExtractionBatchResult:
        """Extrait un fichier source et retourne un ExtractionBatchResult."""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"Fichier introuvable : '{file_path}'")
        res = ExtractionBatchResult()
        fname: str = os.path.basename(file_path)
        stem, ext_raw = os.path.splitext(fname)
        ext: str = ext_raw.lower()
        if self._extract_comm_file(
            file_path, fname, stem, ext, allowed_phones, allowed_emails,
            allowed_chat_names, allowed_chat_titles, res,
        ):
            return res
        raw_txt, err_msg = self._dispatch_document(file_path, fname, ext, allowed_chat_names, allowed_chat_titles, res)
        if err_msg:
            res.warnings.append(err_msg)
        if raw_txt:
            self._collect_identifiers(raw_txt, res)
            per = TextCleaningUtils.resolve_period(raw_txt, fname, file_path)
            cat: str = "PDF" if ext == ".pdf" else ("Images" if ext in {".png", ".jpg", ".jpeg"} else "Documents")
            res.documents.append(ExtractedDocument(per, cat, f"{stem}.txt", raw_txt, file_path))
        return res

    def _dispatch_html_or_whatsapp(
        self, file_path: str, fname: str, ext: str,
        allowed_chat_names: Optional[Set[str]], allowed_chat_titles: Optional[Set[str]],
        res: ExtractionBatchResult,
    ) -> Optional[Tuple[Optional[str], Optional[str]]]:
        """Détecte et extrait un fil Messenger HTML ou un export WhatsApp texte."""
        if ext in {".html", ".htm"}:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_h:
                raw_h: str = f_h.read()
            if ChatFileInspector.is_messenger_html(file_path, raw_h):
                if self._is_chat_title_allowed(file_path, allowed_chat_titles):
                    buckets = ChatFileInspector.extract_messenger_html(file_path, raw_h)
                    stem, _ = os.path.splitext(fname)
                    for per, body in sorted(buckets.items()):
                        self._collect_identifiers(body, res)
                        res.documents.append(ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path))
                return None, None
            return None
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f_t:
            head: str = f_t.read(8192)
        if self.chats.is_whatsapp_text(head):
            if self._is_chat_title_allowed(file_path, allowed_chat_titles):
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f_all:
                    buckets = self.chats.extract_whatsapp_text(file_path, f_all.read(), allowed_chat_names)
                stem, _ = os.path.splitext(fname)
                for per, body in sorted(buckets.items()):
                    self._collect_identifiers(body, res)
                    res.documents.append(ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path))
            return None, None
        return None

    def _dispatch_document(
        self, file_path: str, fname: str, ext: str,
        allowed_chat_names: Optional[Set[str]], allowed_chat_titles: Optional[Set[str]],
        res: ExtractionBatchResult,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Aiguille les formats PDF, images, bureautique et texte/chats."""
        if ext == ".csv" and self.chats.is_contact_catalog(file_path):
            return None, None
        if ext in {".html", ".htm", ".txt", ".md", ".csv", ".log"}:
            chat_res = self._dispatch_html_or_whatsapp(
                file_path, fname, ext, allowed_chat_names, allowed_chat_titles, res
            )
            if chat_res is not None:
                return chat_res
        dispatch_map = {
            ".pdf": lambda: self.office.extract_pdf(file_path, fname),
            ".docx": lambda: self.office.extract_docx(file_path),
            ".odt": lambda: self.office.extract_odt(file_path),
            ".rtf": lambda: self.office.extract_rtf(file_path),
            ".xlsx": lambda: self.office.extract_xlsx(file_path),
            ".xls": lambda: self.office.extract_xlsx(file_path),
            ".pptx": lambda: self.office.extract_pptx(file_path),
            ".html": lambda: self.office.extract_html_or_ics(file_path, False),
            ".htm": lambda: self.office.extract_html_or_ics(file_path, False),
            ".ics": lambda: self.office.extract_html_or_ics(file_path, True),
        }
        if ext in dispatch_map:
            return dispatch_map[ext]()
        if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}:
            return self.office.extract_image(file_path)
        return self.office.extract_text_file(file_path)
