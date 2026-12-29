# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Utilitaires d'extraction de messages et pièces jointes Outlook PST/OST."""

import threading
from typing import Any, Callable, DefaultDict, Dict, List, Optional, Set, Tuple
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


def format_pst_period(msg: Any) -> Tuple[str, str]:
    """Extrait (période AAAA-MM, date affichable) d'un message PST/OST."""
    dt_obj = getattr(msg, "delivery_time", None) or getattr(msg, "creation_time", None)
    if hasattr(dt_obj, "strftime"):
        return dt_obj.strftime("%Y-%m"), dt_obj.strftime("%Y-%m-%d %H:%M:%S")
    raw_dt: str = str(dt_obj or "")
    return (
        TextCleaningUtils.detect_period(raw_dt) or "Date_Inconnue",
        raw_dt or "Date inconnue",
    )


def extract_pst_pdfs(
    msg: Any, pdf_reader: Callable[[bytes, str], Optional[str]]
) -> List[str]:
    """Extrait le texte des pièces jointes PDF d'un message PST/OST."""
    pdfs: List[str] = []
    for j in range(int(getattr(msg, "number_of_attachments", 0) or 0)):
        att = msg.get_attachment(j)
        fn: str = str(getattr(att, "name", "") or "")
        sz: int = int(getattr(att, "size", 0) or 0)
        if fn.lower().endswith(".pdf") and sz > 0 and hasattr(att, "read_buffer"):
            pt = pdf_reader(att.read_buffer(sz), fn)
            if pt:
                pdfs.append(pt)
    return pdfs


def walk_pst_folder_recursive(
    folder: Any,
    parse_msg_fn: Callable[[Any], Optional[Tuple[str, str]]],
    by_month: DefaultDict[str, List[str]],
    progress_state: List[int],
    on_progress: Optional[ProgressCallback] = None,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Parcourt récursivement messages et sous-dossiers d'une archive PST/OST."""
    for idx in range(int(getattr(folder, "number_of_sub_messages", 0) or 0)):
        if stop_event is not None and stop_event.is_set():
            return
        progress_state[0] += 1
        if on_progress is not None and (
            progress_state[0] == 1 or progress_state[0] % 15 == 0
        ):
            on_progress(progress_state[0], 0)
        item = parse_msg_fn(folder.get_sub_message(idx))
        if item:
            by_month[item[0]].append(item[1])
    for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
        if stop_event is not None and stop_event.is_set():
            return
        walk_pst_folder_recursive(
            folder.get_sub_folder(s_idx),
            parse_msg_fn,
            by_month,
            progress_state,
            on_progress,
            stop_event,
        )
