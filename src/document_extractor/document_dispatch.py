# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Aiguillage des documents bureautiques, PDF, images et fils HTML/WhatsApp."""

import os
from typing import Optional, Set, Tuple
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.chat_inspector import ChatFileInspector
from document_extractor.models import ExtractedDocument, ExtractionBatchResult
from document_extractor.office_extractor import OfficeAndDocumentExtractor


def dispatch_html_or_whatsapp(
    chats: MultiPlatformChatExtractor,
    file_path: str,
    fname: str,
    ext: str,
    allowed_chat_names: Optional[Set[str]],
    allowed_chat_titles: Optional[Set[str]],
    is_title_allowed_fn: object,
    collect_ids_fn: object,
    res: ExtractionBatchResult,
) -> Optional[Tuple[Optional[str], Optional[str]]]:
    """Détecte et extrait un fil Messenger HTML ou un export WhatsApp texte."""
    if ext in {".html", ".htm"}:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f_h:
            raw_h: str = f_h.read()
        if ChatFileInspector.is_messenger_html(file_path, raw_h):
            if is_title_allowed_fn(file_path, allowed_chat_titles):  # type: ignore[operator]
                buckets = ChatFileInspector.extract_messenger_html(file_path, raw_h)
                stem, _ = os.path.splitext(fname)
                for per, body in sorted(buckets.items()):
                    collect_ids_fn(body, res)  # type: ignore[operator]
                    res.documents.append(
                        ExtractedDocument(
                            per, "Chats", f"chat_{stem}.txt", body, file_path
                        )
                    )
            return None, None
        return None
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f_t:
        head: str = f_t.read(8192)
    if chats.is_whatsapp_text(head):
        if is_title_allowed_fn(file_path, allowed_chat_titles):  # type: ignore[operator]
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_all:
                buckets = chats.extract_whatsapp_text(
                    file_path, f_all.read(), allowed_chat_names
                )
            stem, _ = os.path.splitext(fname)
            for per, body in sorted(buckets.items()):
                collect_ids_fn(body, res)  # type: ignore[operator]
                res.documents.append(
                    ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path)
                )
        return None, None
    return None


def dispatch_office_or_text(
    office: OfficeAndDocumentExtractor,
    file_path: str,
    fname: str,
    ext: str,
) -> Tuple[Optional[str], Optional[str]]:
    """Extrait les formats bureautiques, PDF, images, agendas ou texte brut."""
    dispatch_map = {
        ".pdf": lambda: office.extract_pdf(file_path, fname),
        ".docx": lambda: office.extract_docx(file_path),
        ".odt": lambda: office.extract_odt(file_path),
        ".rtf": lambda: office.extract_rtf(file_path),
        ".xlsx": lambda: office.extract_xlsx(file_path),
        ".xls": lambda: office.extract_xlsx(file_path),
        ".pptx": lambda: office.extract_pptx(file_path),
        ".html": lambda: office.extract_html_or_ics(file_path, False),
        ".htm": lambda: office.extract_html_or_ics(file_path, False),
        ".ics": lambda: office.extract_html_or_ics(file_path, True),
    }
    if ext in dispatch_map:
        return dispatch_map[ext]()
    if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}:
        return office.extract_image(file_path)
    return office.extract_text_file(file_path)
