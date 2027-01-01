# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Vérifie la conformité SPDX, docstrings et backticks sur DocumentExtractor."""

import ast
import os
from typing import Iterable, List, Optional

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPDX_LINE: str = "# SPDX-License-Identifier: GPL-3.0-or-later"
TRIPLE_BT: str = chr(96) * 3


def iter_python_files() -> Iterable[str]:
    """Énumère les fichiers .py dans src/document_extractor, tools et tests."""
    for folder in (os.path.join("src", "document_extractor"), "tools", "tests"):
        base: str = os.path.join(ROOT_DIR, folder)
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in sorted(dirs) if d != "__pycache__"]
            for fn in sorted(files):
                if fn.endswith(".py"):
                    yield os.path.join(root, fn)


def check_file(filepath: str, check_docstrings: bool = True) -> List[str]:
    """Audite un fichier Python (licence SPDX GPL v3, backticks, docstrings)."""
    errors: List[str] = []
    rel: str = os.path.relpath(filepath, ROOT_DIR)
    with open(filepath, "r", encoding="utf-8") as f_in:
        src: str = f_in.read()
    lines: List[str] = src.splitlines()
    if not lines or SPDX_LINE not in lines[:4]:
        errors.append(f"{rel}:1: en-tête SPDX GPL-3.0-or-later manquant")
    if TRIPLE_BT in src:
        errors.append(f"{rel}:1: triple backtick littéral interdit")
    if not check_docstrings:
        return errors
    tree = ast.parse(src, filename=rel)
    if not ast.get_docstring(tree):
        errors.append(f"{rel}:1: docstring de module manquante")
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not ast.get_docstring(node):
                errors.append(
                    f"{rel}:{node.lineno}: docstring manquante sur {node.name}"
                )
    return errors


def main(argv: Optional[List[str]] = None) -> int:
    """Audite l'ensemble du dépôt et retourne 1 si une règle est violée."""
    all_errors: List[str] = []
    for fp in iter_python_files():
        rel: str = os.path.relpath(fp, ROOT_DIR).replace("\\", "/")
        all_errors.extend(check_file(fp, check_docstrings=not rel.startswith("tests/")))
    if all_errors:
        for err in all_errors:
            print(f"[ERREUR REGLE] {err}", flush=True)
        return 1
    print("[OK] Toutes les règles de code sont respectées.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
