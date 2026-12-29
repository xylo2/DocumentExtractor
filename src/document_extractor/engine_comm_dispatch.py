# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Dispatch d'extraction des courriels, SMS et messageries JSON/VTT."""

import json
import threading
from typing import Callable, Dict, Optional, Set
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.chat_inspector import ChatFileInspector
from document_extractor.email_extractor import EmailArchiveExtractor
from document_extractor.models import ExtractedDocument, ExtractionBatchResult
from document_extractor.outlook_extractor import OutlookArchiveExtractor
from document_extractor.sms_extractor import SmsXmlExtractor
from document_extractor.teams_extractor import TeamsChatExtractor
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


def is_chat_title_allowed(
    file_path: str, allowed_chat_titles: Optional[Set[str]]
) -> bool:
    """Vérifie si le titre de la conversation est autorisé."""
    if allowed_chat_titles is None:
        return True
    meta = ChatFileInspector.inspect_chat_file(file_path)
    if not meta:
        return True
    norm_t: str = TextCleaningUtils.normalize_word(str(meta.get("title") or ""))
    return norm_t in allowed_chat_titles


def dispatch_chat_json_or_vtt(
    chats: MultiPlatformChatExtractor,
    teams: TeamsChatExtractor,
    file_path: str,
    fname: str,
    stem: str,
    ext: str,
    allowed_chat_names: Optional[Set[str]],
    allowed_chat_titles: Optional[Set[str]],
    collect_ids_fn: Callable[[str, ExtractionBatchResult], None],
    res: ExtractionBatchResult,
    on_progress: Optional[ProgressCallback] = None,
) -> bool:
    """Extrait une conversation JSON ou une transcription WebVTT Teams."""
    if ext == ".json":
        if fname.lower() not in {
            "user_info.json",
            "group_info.json",
        } and is_chat_title_allowed(file_path, allowed_chat_titles):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_j:
                payload = json.load(f_j)
            buckets = (
                teams.extract_teams_json(file_path, payload, res.discovered_emails)
                if teams.is_teams_json_payload(payload)
                else chats.extract_json_chat(
                    file_path, payload, allowed_chat_names, on_progress=on_progress
                )
            )
            for per, body in sorted(buckets.items()):
                collect_ids_fn(body, res)
                res.documents.append(
                    ExtractedDocument(per, "Chats", f"chat_{stem}.txt", body, file_path)
                )
        return True
    if ext == ".vtt" and teams.is_teams_vtt_file(file_path):
        if is_chat_title_allowed(file_path, allowed_chat_titles):
            vtt_txt, vtt_per = teams.extract_teams_vtt(file_path)
            if vtt_txt:
                collect_ids_fn(vtt_txt, res)
                res.documents.append(
                    ExtractedDocument(
                        vtt_per, "Chats", f"chat_{stem}.txt", vtt_txt, file_path
                    )
                )
        return True
    return False


def dispatch_email_archive(
    emails: EmailArchiveExtractor,
    outlook: OutlookArchiveExtractor,
    stop_event: threading.Event,
    file_path: str,
    stem: str,
    ext: str,
    allowed_emails: Optional[Set[str]],
    allowed_email_subjects: Optional[Set[str]],
    res: ExtractionBatchResult,
    on_progress: Optional[ProgressCallback] = None,
) -> None:
    """Extrait une archive ou un message e-mail filtré par contacts et objets."""
    if ext in {".eml", ".mbox"}:
        by_m, err = emails.extract_eml_or_mbox(
            file_path,
            allowed_emails,
            res.discovered_emails,
            allowed_email_subjects,
            on_progress=on_progress,
        )
    elif ext == ".msg":
        by_m, err = outlook.extract_msg(
            file_path, allowed_emails, res.discovered_emails, allowed_email_subjects
        )
    else:
        by_m, err = outlook.extract_pst_or_ost(
            file_path,
            allowed_emails,
            res.discovered_emails,
            allowed_email_subjects,
            on_progress=on_progress,
            stop_event=stop_event,
        )
    if err:
        res.warnings.append(err)
    for per, blocks in sorted(by_m.items()):
        res.documents.append(
            ExtractedDocument(
                per, "Emails", f"emails_{stem}.txt", "".join(blocks), file_path
            )
        )


def dispatch_sms_xml(
    sms: SmsXmlExtractor,
    file_path: str,
    stem: str,
    allowed_phones: Optional[Dict[str, str]],
    res: ExtractionBatchResult,
    on_progress: Optional[ProgressCallback] = None,
) -> None:
    """Extrait un export SMS XML dans le résultat."""
    by_m, errs = sms.extract_sms_xml(
        file_path, allowed_phones, res.discovered_phones, on_progress=on_progress
    )
    res.warnings.extend(errs)
    for per, body in sorted(by_m.items()):
        res.documents.append(
            ExtractedDocument(per, "SMS", f"sms_{stem}.txt", body, file_path)
        )
