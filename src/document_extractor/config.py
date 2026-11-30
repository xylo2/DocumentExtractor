# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Configuration du moteur d'extraction multi-formats."""

from dataclasses import dataclass


@dataclass
class ExtractorConfig:
    """Paramètres d'exécution de DocumentExtractor."""

    enable_ocr: bool = True
    enable_audio: bool = True
    enable_diarization: bool = True
    whisper_model: str = "base"
    ignore_google_chat_images: bool = True
    cache_dir: str = ""
    main_character_token: str = "{MAIN_CHARACTER}"
