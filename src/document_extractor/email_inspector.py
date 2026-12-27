# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Inspection rapide des en-têtes d'e-mails (.eml, .mbox, .msg, .pst, .ost)."""

import email
from email.header import decode_header
from email.utils import getaddresses
import mailbox
import os
import re
from typing import Any, Callable, Dict, List, Optional, Set

_REPLY_PREFIX_RE = re.compile(r"^(?:\s*(?:re|fw|fwd|tr|rep|rép)\s*:\s*)+", re.I)


class EmailArchiveInspector:
    """Analyse les correspondants et fils de discussion sans décoder les corps."""

    EMAIL_EXTS = frozenset({".eml", ".mbox", ".msg", ".pst", ".ost"})

    @classmethod
    def is_email_archive(cls, file_path: str) -> bool:
        """Indique si le fichier est une archive ou un message e-mail supporté."""
        if not file_path or not os.path.isfile(file_path):
            return False
        return os.path.splitext(file_path)[-1].lower() in cls.EMAIL_EXTS

    @staticmethod
    def normalize_subject(raw_subject: Optional[str]) -> str:
        """Supprime les préfixes Re:/Fwd:/TR: pour regrouper un fil."""
        cleaned: str = " ".join(str(raw_subject or "").split()).strip()
        stripped: str = _REPLY_PREFIX_RE.sub("", cleaned).strip()
        return stripped or cleaned or "(Sans objet)"

    @staticmethod
    def _decode_header(raw_val: Optional[str]) -> str:
        """Décode un en-tête MIME RFC 2047."""
        if not raw_val:
            return ""
        parts: List[str] = []
        for chunk, enc in decode_header(raw_val):
            if isinstance(chunk, bytes):
                parts.append(chunk.decode(enc or "utf-8", errors="ignore"))
            else:
                parts.append(str(chunk))
        return "".join(parts).strip()

    @classmethod
    def _extract_addresses_from_raw_headers(cls, raw_headers: str) -> List[str]:
        """Extrait les valeurs From/To/Cc depuis un bloc d'en-têtes SMTP."""
        if not raw_headers:
            return []
        parsed_msg = email.message_from_string(raw_headers)
        vals: List[str] = []
        for key in ("From", "To", "Cc"):
            decoded: str = cls._decode_header(parsed_msg.get(key))
            if decoded:
                vals.append(decoded)
        return vals

    @staticmethod
    def _record_message_headers(
        raw_headers: List[str],
        raw_subject: str,
        contacts: Dict[str, str],
        threads: Dict[str, Dict[str, Any]],
        contact_counts: Optional[Dict[str, int]] = None,
    ) -> None:
        """Agrège les participants et le compteur d'un message dans son fil."""
        subj: str = EmailArchiveInspector.normalize_subject(raw_subject)
        thread = threads.setdefault(
            subj.lower(),
            {"title": subj, "participants": [], "emails": set(), "count": 0},
        )
        thread["count"] = int(thread["count"]) + 1
        seen_in_msg: Set[str] = set()
        for hdr in raw_headers:
            if not hdr:
                continue
            for disp_name, addr in getaddresses([hdr]):
                low: str = addr.strip().lower()
                if "@" not in low:
                    continue
                clean_d: str = " ".join(disp_name.split()).strip()
                if low not in contacts or (not contacts[low] and clean_d):
                    contacts[low] = clean_d
                if contact_counts is not None and low not in seen_in_msg:
                    seen_in_msg.add(low)
                    contact_counts[low] = int(contact_counts.get(low, 0)) + 1
                label: str = f"{clean_d} ({low})" if clean_d else low
                if low not in thread["emails"]:
                    thread["emails"].add(low)
                    thread["participants"].append(label)

    @staticmethod
    def _emit_progress(
        on_progress: Optional[Callable[..., None]], current: int, total: int
    ) -> None:
        """Appelle le rappel de progression (signature 2 ou 1 argument)."""
        if on_progress is None:
            return
        try:
            on_progress(current, total)
        except TypeError:
            on_progress(current)

    @classmethod
    def _scan_eml_or_mbox(
        cls,
        file_path: str,
        ext: str,
        contacts: Dict[str, str],
        threads: Dict[str, Dict[str, Any]],
        contact_counts: Dict[str, int],
        on_progress: Optional[Callable[..., None]] = None,
    ) -> None:
        """Parcourt uniquement les en-têtes d'un .eml ou .mbox."""
        mbox_h: Optional[mailbox.mbox] = None
        seen_count: int = 0
        try:
            if ext == ".eml":
                with open(file_path, "rb") as f_in:
                    msgs: Any = (email.message_from_binary_file(f_in),)
            else:
                mbox_h = mailbox.mbox(file_path)
                msgs = mbox_h
            for msg in msgs:
                hdrs = [cls._decode_header(msg.get(k)) for k in ("From", "To", "Cc")]
                subj = cls._decode_header(msg.get("Subject"))
                cls._record_message_headers(
                    hdrs, subj, contacts, threads, contact_counts
                )
                seen_count += 1
                if seen_count % 250 == 0:
                    cls._emit_progress(on_progress, seen_count, 0)
        except Exception:
            pass
        finally:
            if mbox_h is not None:
                mbox_h.close()

    @classmethod
    def _scan_msg(
        cls,
        file_path: str,
        contacts: Dict[str, str],
        threads: Dict[str, Dict[str, Any]],
        contact_counts: Dict[str, int],
    ) -> None:
        """Inspecte les métadonnées d'un message Outlook .msg."""
        try:
            import extract_msg
        except ImportError:
            return
        msg_obj: Optional[Any] = None
        try:
            msg_obj = extract_msg.Message(file_path)
            hdrs = [
                str(getattr(msg_obj, attr, "") or "").strip()
                for attr in ("sender", "to", "cc")
            ]
            subj = str(getattr(msg_obj, "subject", "") or "").strip()
            cls._record_message_headers(hdrs, subj, contacts, threads, contact_counts)
        except Exception:
            pass
        finally:
            if msg_obj is not None and hasattr(msg_obj, "close"):
                msg_obj.close()

    @classmethod
    def _count_pst_messages(cls, folder: Any) -> int:
        """Compte rapidement le nombre total de messages dans l'arbre PST."""
        total: int = int(getattr(folder, "number_of_sub_messages", 0) or 0)
        for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
            total += cls._count_pst_messages(folder.get_sub_folder(s_idx))
        return total

    @classmethod
    def _walk_pst_headers(
        cls,
        folder: Any,
        contacts: Dict[str, str],
        threads: Dict[str, Dict[str, Any]],
        contact_counts: Dict[str, int],
        state: List[int],
        on_progress: Optional[Callable[..., None]] = None,
    ) -> None:
        """Parcourt récursivement les en-têtes d'un dossier PST/OST."""
        for idx in range(int(getattr(folder, "number_of_sub_messages", 0) or 0)):
            msg = folder.get_sub_message(idx)
            hdrs_raw = str(getattr(msg, "transport_headers", "") or "")
            sender_s = str(getattr(msg, "sender_name", "") or "").strip()
            subj = str(getattr(msg, "subject", "") or "").strip()
            hdr_list = [sender_s] + cls._extract_addresses_from_raw_headers(hdrs_raw)
            cls._record_message_headers(
                hdr_list, subj, contacts, threads, contact_counts
            )
            state[0] += 1
            if state[0] % 250 == 0:
                cls._emit_progress(on_progress, state[0], state[1])
        for s_idx in range(int(getattr(folder, "number_of_sub_folders", 0) or 0)):
            cls._walk_pst_headers(
                folder.get_sub_folder(s_idx),
                contacts,
                threads,
                contact_counts,
                state,
                on_progress,
            )

    @classmethod
    def _scan_pst_or_ost(
        cls,
        file_path: str,
        contacts: Dict[str, str],
        threads: Dict[str, Dict[str, Any]],
        contact_counts: Dict[str, int],
        on_progress: Optional[Callable[..., None]] = None,
    ) -> None:
        """Ouvre une archive .pst ou .ost pour indexer ses en-têtes."""
        try:
            import pypff
        except ImportError:
            return
        pst_file = pypff.file()
        try:
            pst_file.open(file_path)
            root = pst_file.get_root_folder()
            if root is not None:
                total_est: int = cls._count_pst_messages(root)
                cls._emit_progress(on_progress, 0, total_est)
                cls._walk_pst_headers(
                    root, contacts, threads, contact_counts, [0, total_est], on_progress
                )
        except Exception:
            pass
        finally:
            try:
                pst_file.close()
            except Exception:
                pass

    @classmethod
    def inspect_email_archive(
        cls,
        file_path: str,
        on_progress: Optional[Callable[..., None]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retourne les correspondants et fils de discussion d'un fichier e-mail."""
        if not cls.is_email_archive(file_path):
            return None
        ext: str = os.path.splitext(file_path)[-1].lower()
        contacts: Dict[str, str] = {}
        threads: Dict[str, Dict[str, Any]] = {}
        contact_counts: Dict[str, int] = {}
        if ext in {".eml", ".mbox"}:
            cls._scan_eml_or_mbox(
                file_path, ext, contacts, threads, contact_counts, on_progress
            )
        elif ext == ".msg":
            cls._scan_msg(file_path, contacts, threads, contact_counts)
        elif ext in {".pst", ".ost"}:
            cls._scan_pst_or_ost(
                file_path, contacts, threads, contact_counts, on_progress
            )
        formatted_threads: List[Dict[str, Any]] = []
        for entry in threads.values():
            formatted_threads.append(
                {
                    "platform": "Email",
                    "title": entry["title"],
                    "participants": list(entry["participants"]),
                    "emails": sorted(entry["emails"]),
                    "count": int(entry["count"]),
                }
            )
        formatted_threads.sort(
            key=lambda it: (-int(it["count"]), str(it["title"]).lower())
        )
        total: int = sum(int(t["count"]) for t in formatted_threads)
        cls._emit_progress(on_progress, total, total)
        return {
            "platform": "Email",
            "contacts": contacts,
            "contact_counts": contact_counts,
            "threads": formatted_threads,
            "total_messages": total,
        }
