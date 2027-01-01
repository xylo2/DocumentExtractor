# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Aiguillage des documents bureautiques, PDF, images et fils HTML/WhatsApp."""

import os
from typing import Callable, Dict, Optional, Set, Tuple
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.chat_inspector import ChatFileInspector
from document_extractor.models import ExtractedDocument, ExtractionBatchResult
from document_extractor.office_extractor import OfficeAndDocumentExtractor
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


def _append_chat_buckets(
    buckets: Dict[str, str],
    stem: str,
    file_path: str,
    collect_ids_fn: Callable[[str, ExtractionBatchResult], None],
    res: ExtractionBatchResult,
) -> None:
    """Ajoute chaque mois extrait d'une conversation au résultat."""
    for per, body in sorted(buckets.items()):
        collect_ids_fn(body, res)
        doc = ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path)
        res.documents.append(doc)


def dispatch_html_or_whatsapp(
    chats: MultiPlatformChatExtractor,
    file_path: str,
    fname: str,
    ext: str,
    allowed_chat_names: Optional[Set[str]],
    allowed_chat_titles: Optional[Set[str]],
    is_title_allowed_fn: Callable[[str, Optional[Set[str]]], bool],
    collect_ids_fn: Callable[[str, ExtractionBatchResult], None],
    res: ExtractionBatchResult,
) -> Optional[Tuple[Optional[str], Optional[str]]]:
    """Détecte et extrait un fil Messenger HTML ou un export WhatsApp texte."""
    stem, _ = os.path.splitext(fname)
    if ext in {".html", ".htm"}:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f_h:
            raw_h: str = f_h.read()
        if not ChatFileInspector.is_messenger_html(file_path, raw_h):
            return None
        if is_title_allowed_fn(file_path, allowed_chat_titles):
            buckets = ChatFileInspector.extract_messenger_html(file_path, raw_h)
            _append_chat_buckets(buckets, stem, file_path, collect_ids_fn, res)
        return None, None
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f_t:
        head: str = f_t.read(8192)
    if not chats.is_whatsapp_text(head):
        return None
    if is_title_allowed_fn(file_path, allowed_chat_titles):
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f_all:
            raw_wa: str = f_all.read()
        buckets = chats.extract_whatsapp_text(file_path, raw_wa, allowed_chat_names)
        _append_chat_buckets(buckets, stem, file_path, collect_ids_fn, res)
    return None, None


def dispatch_office_or_text(
    office: OfficeAndDocumentExtractor,
    file_path: str,
    fname: str,
    ext: str,
    on_progress: Optional[ProgressCallback] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Extrait les formats bureautiques, PDF, images, agendas ou texte brut."""
    dispatch_map = {
        ".pdf": lambda: office.extract_pdf(file_path, fname, on_progress=on_progress),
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


def extract_office_fallback(
    office: OfficeAndDocumentExtractor,
    file_path: str,
    fname: str,
    stem: str,
    ext: str,
    collect_ids_fn: Callable[[str, ExtractionBatchResult], None],
    res: ExtractionBatchResult,
    on_progress: Optional[ProgressCallback] = None,
) -> None:
    """Extrait un document bureautique, PDF, image ou texte brut."""
    raw_txt, err_msg = dispatch_office_or_text(
        office, file_path, fname, ext, on_progress=on_progress
    )
    if err_msg:
        res.warnings.append(err_msg)
    if raw_txt:
        collect_ids_fn(raw_txt, res)
        per = TextCleaningUtils.resolve_period(raw_txt, fname, file_path)
        cat: str = (
            "PDF"
            if ext == ".pdf"
            else ("Images" if ext in {".png", ".jpg", ".jpeg"} else "Documents")
        )
        res.documents.append(
            ExtractedDocument(per, cat, f"{stem}.txt", raw_txt, file_path)
        )
