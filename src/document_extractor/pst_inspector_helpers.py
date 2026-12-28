# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Parcours rapide des dossiers et en-têtes PST/OST pour EmailArchiveInspector."""

import time
from typing import Any, Callable, Dict, List, Optional


def emit_scan_progress(
    on_progress: Optional[Callable[..., None]], current: int, total: int
) -> None:
    """Appelle le rappel de progression (signature 2 ou 1 argument)."""
    if on_progress is None:
        return
    try:
        on_progress(current, total)
    except TypeError:
        on_progress(current)


def count_pst_messages(
    folder: Any,
    state: Optional[List[Any]] = None,
    on_progress: Optional[Callable[..., None]] = None,
) -> int:
    """Compte les messages PST tout en signalant l'exploration des dossiers."""
    total: int = int(getattr(folder, "number_of_sub_messages", 0) or 0)
    if state is not None:
        state[0] += 1
        state[1] += total
        now: float = time.monotonic()
        if state[0] == 1 or (now - state[2]) >= 0.2:
            state[2] = now
            emit_scan_progress(on_progress, 0, -state[1])
    for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
        total += count_pst_messages(folder.get_sub_folder(s_idx), state, on_progress)
    return total


def walk_pst_headers(
    folder: Any,
    extract_headers_fn: Callable[[str], List[str]],
    record_msg_fn: Callable[..., None],
    contacts: Dict[str, str],
    threads: Dict[str, Dict[str, Any]],
    contact_counts: Dict[str, int],
    state: List[Any],
    on_progress: Optional[Callable[..., None]] = None,
) -> None:
    """Parcourt récursivement les en-têtes d'un dossier PST/OST."""
    for idx in range(int(getattr(folder, "number_of_sub_messages", 0) or 0)):
        msg = folder.get_sub_message(idx)
        hdrs_raw = str(getattr(msg, "transport_headers", "") or "")
        sender_s = str(getattr(msg, "sender_name", "") or "").strip()
        subj = str(getattr(msg, "subject", "") or "").strip()
        hdr_list = [sender_s] + extract_headers_fn(hdrs_raw)
        record_msg_fn(hdr_list, subj, contacts, threads, contact_counts)
        state[0] += 1
        now: float = time.monotonic()
        if state[0] == 1 or state[0] % 25 == 0 or (now - state[2]) >= 0.25:
            state[2] = now
            emit_scan_progress(on_progress, state[0], state[1])
    for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
        walk_pst_headers(
            folder.get_sub_folder(s_idx),
            extract_headers_fn,
            record_msg_fn,
            contacts,
            threads,
            contact_counts,
            state,
            on_progress,
        )
