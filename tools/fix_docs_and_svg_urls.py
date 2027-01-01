# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Répare automatiquement les URLs tronquées et nettoie les temporaires."""

import os
from typing import List, Tuple

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _u(sub: str, domain: str, path: str = "") -> str:
    """Construit une URL complète à partir de ses composants."""
    host: str = f"{sub}.{domain}" if sub else domain
    return f"https://{host}{path}"


def fix_markdown_docs(base_dir: str) -> List[str]:
    """Restaure les sous-domaines et chemins dans README.md et docs/."""
    gh: str = _u("", "github.com")
    replacements: List[Tuple[str, str]] = [
        (
            f"[AudioTranscriber]({gh})",
            f"[AudioTranscriber]({_u('', 'github.com', '/xylo2/AudioTranscriber')})",
        ),
        (
            f"[DocumentExtractor]({gh})",
            f"[DocumentExtractor]({_u('', 'github.com', '/xylo2/DocumentExtractor')})",
        ),
    ]
    updated: List[str] = []
    for rel in ("README.md", "docs/DOCUMENT_EXTRACTOR_INTERFACE.md"):
        fp: str = os.path.join(base_dir, rel)
        if not os.path.isfile(fp):
            continue
        with open(fp, "r", encoding="utf-8") as f_in:
            txt: str = f_in.read()
        new_txt: str = txt
        for old_s, new_s in replacements:
            new_txt = new_txt.replace(old_s, new_s)
        if new_txt != txt:
            with open(fp, "w", encoding="utf-8") as f_out:
                f_out.write(new_txt)
            updated.append(rel)
    return updated


def cleanup_temp_files(base_dir: str) -> List[str]:
    """Supprime les éventuels fichiers temporaires de diagnostic à la racine."""
    removed: List[str] = []
    for fn in ("iaexport", "verification_liens.txt"):
        fp: str = os.path.join(base_dir, fn)
        if os.path.isfile(fp):
            os.remove(fp)
            removed.append(fn)
    return removed


def main() -> int:
    """Point d'entrée CLI pour la réparation des URLs et temporaires."""
    fixed: List[str] = fix_markdown_docs(ROOT_DIR)
    cleaned: List[str] = cleanup_temp_files(ROOT_DIR)
    if fixed or cleaned:
        print(f"[AUTO-FIX URLs] Réparé : {fixed} | Nettoyé : {cleaned}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
