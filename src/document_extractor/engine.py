# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Façade publique DocumentExtractor orchestrant tous les formats."""

import os
import threading
from typing import Any, Callable, Dict, FrozenSet, Optional, Set
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.chat_inspector import ChatFileInspector
from document_extractor.config import ExtractorConfig
from document_extractor.document_dispatch import (
    dispatch_html_or_whatsapp,
    extract_office_fallback,
)
from document_extractor.email_extractor import EmailArchiveExtractor
from document_extractor.email_inspector import EmailArchiveInspector
from document_extractor.engine_comm_dispatch import (
    dispatch_chat_json_or_vtt,
    dispatch_email_archive,
    dispatch_sms_xml,
    is_chat_title_allowed,
)
from document_extractor.models import ExtractionBatchResult
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.outlook_extractor import OutlookArchiveExtractor
from document_extractor.sms_extractor import SmsXmlExtractor
from document_extractor.teams_extractor import TeamsChatExtractor
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


class DocumentExtractor:
    """Façade unifiée d'extraction multi-formats (PDF, Office, Mails, SMS, Chats)."""

    SUPPORTED_EXTENSIONS: FrozenSet[str] = frozenset(
        {
            ".pdf",
            ".docx",
            ".odt",
            ".rtf",
            ".xlsx",
            ".xls",
            ".pptx",
            ".html",
            ".htm",
            ".txt",
            ".md",
            ".csv",
            ".log",
            ".ics",
            ".xml",
            ".eml",
            ".mbox",
            ".msg",
            ".pst",
            ".ost",
            ".json",
            ".vtt",
        }
    )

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
        return os.path.splitext(file_path)[-1].lower() in cls.SUPPORTED_EXTENSIONS

    @staticmethod
    def is_contact_catalog(file_path: str) -> bool:
        """Détecte si un .csv ou .vcf est un carnet de contacts."""
        return MultiPlatformChatExtractor.is_contact_catalog(file_path)

    @staticmethod
    def inspect_chat_file(file_path: str) -> Optional[Dict[str, Any]]:
        """Retourne les métadonnées d'un export de messagerie ou None."""
        return ChatFileInspector.inspect_chat_file(file_path)

    @staticmethod
    def inspect_email_archive(
        file_path: str, on_progress: Optional[Callable[[int], None]] = None
    ) -> Optional[Dict[str, Any]]:
        """Retourne les correspondants et fils de discussion d'une archive e-mail."""
        return EmailArchiveInspector.inspect_email_archive(
            file_path, on_progress=on_progress
        )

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

    def _route_structured_comm(
        self,
        file_path: str,
        fname: str,
        stem: str,
        ext: str,
        filters: Dict[str, Any],
        res: ExtractionBatchResult,
        on_progress: Optional[ProgressCallback],
    ) -> bool:
        """Traite les formats structurés (XML SMS, courriels, chats JSON/VTT)."""
        if ext == ".xml":
            dispatch_sms_xml(
                self.sms, file_path, stem, filters["phones"], res, on_progress
            )
            return True
        if ext in {".eml", ".mbox", ".msg", ".pst", ".ost"}:
            dispatch_email_archive(
                self.emails,
                self.outlook,
                self.stop_event,
                file_path,
                stem,
                ext,
                filters["emails"],
                filters["subjects"],
                res,
                on_progress,
            )
            return True
        return dispatch_chat_json_or_vtt(
            self.chats,
            self.teams,
            file_path,
            fname,
            stem,
            ext,
            filters["chat_names"],
            filters["chat_titles"],
            self._collect_identifiers,
            res,
            on_progress,
        )

    def _extract_document_or_chat_text(
        self,
        file_path: str,
        fname: str,
        stem: str,
        ext: str,
        filters: Dict[str, Any],
        res: ExtractionBatchResult,
        on_progress: Optional[ProgressCallback],
    ) -> None:
        """Extrait un fil HTML/WhatsApp ou un document bureautique/PDF."""
        if (
            ext in {".html", ".htm", ".txt", ".md", ".csv", ".log"}
            and dispatch_html_or_whatsapp(
                self.chats,
                file_path,
                fname,
                ext,
                filters["chat_names"],
                filters["chat_titles"],
                is_chat_title_allowed,
                self._collect_identifiers,
                res,
            )
            is not None
        ):
            return
        extract_office_fallback(
            self.office,
            file_path,
            fname,
            stem,
            ext,
            self._collect_identifiers,
            res,
            on_progress=on_progress,
        )

    def extract_file(
        self,
        file_path: str,
        allowed_phones: Optional[Dict[str, str]] = None,
        allowed_emails: Optional[Set[str]] = None,
        allowed_chat_names: Optional[Set[str]] = None,
        allowed_chat_titles: Optional[Set[str]] = None,
        allowed_email_subjects: Optional[Set[str]] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> ExtractionBatchResult:
        """Extrait un fichier source et retourne un ExtractionBatchResult."""
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"Fichier introuvable : '{file_path}'")
        res = ExtractionBatchResult()
        fname: str = os.path.basename(file_path)
        stem, ext_raw = os.path.splitext(fname)
        ext: str = ext_raw.lower()
        filters: Dict[str, Any] = {
            "phones": allowed_phones,
            "emails": allowed_emails,
            "chat_names": allowed_chat_names,
            "chat_titles": allowed_chat_titles,
            "subjects": allowed_email_subjects,
        }
        if self._route_structured_comm(
            file_path, fname, stem, ext, filters, res, on_progress
        ):
            return res
        if ext == ".csv" and self.chats.is_contact_catalog(file_path):
            return res
        self._extract_document_or_chat_text(
            file_path, fname, stem, ext, filters, res, on_progress
        )
        return res
