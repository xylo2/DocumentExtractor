# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée public de la librairie DocumentExtractor."""

from document_extractor.config import ExtractorConfig
from document_extractor.engine import DocumentExtractor
from document_extractor.metadata_cleaner import MetadataCleaner
from document_extractor.models import ExtractedDocument, ExtractionBatchResult

__version__: str = "0.1.0"
__all__ = [
    "DocumentExtractor",
    "ExtractedDocument",
    "ExtractionBatchResult",
    "ExtractorConfig",
    "MetadataCleaner",
    "__version__",
]
