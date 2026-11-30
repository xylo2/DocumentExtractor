# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Modèles de données retournés par DocumentExtractor."""

from dataclasses import dataclass, field
from typing import List, Set


@dataclass
class ExtractedDocument:
    """Représente une pièce extraite et classée par période."""

    period: str
    category: str
    suggested_filename: str
    content: str
    source_path: str


@dataclass
class ExtractionBatchResult:
    """Résultat complet de l'extraction d'un fichier source."""

    documents: List[ExtractedDocument] = field(default_factory=list)
    discovered_phones: Set[str] = field(default_factory=set)
    discovered_emails: Set[str] = field(default_factory=set)
    warnings: List[str] = field(default_factory=list)
