# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur pour PDF (natif + OCR), images, bureautique et texte."""

import os
from typing import Any, List, Optional, Tuple


class OfficeAndDocumentExtractor:
    """Extrait le texte des documents bureautiques, PDF, images et textes."""

    def __init__(self, enable_ocr: bool = True) -> None:
        """Initialise l'extracteur avec chargement paresseux de RapidOCR."""
        self.enable_ocr: bool = enable_ocr
        self._ocr_engine: Optional[Any] = None

    @property
    def ocr_engine(self) -> Optional[Any]:
        """Charge paresseusement RapidOCR si activé."""
        if not self.enable_ocr:
            return None
        if self._ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._ocr_engine = RapidOCR()
        return self._ocr_engine

    def run_ocr_on_bytes(self, image_bytes: bytes) -> str:
        """Exécute l'OCR sur un tampon binaire d'image."""
        engine = self.ocr_engine
        if not engine:
            return ""
        result, _ = engine(image_bytes)
        if not result:
            return ""
        lines: List[str] = []
        for item in result:
            if isinstance(item, str):
                lines.append(item)
            elif isinstance(item, (list, tuple)) and len(item) > 1:
                lines.append(str(next(iter(item[1:]))))
        return "\n".join(lines)

    def extract_pdf(
        self, pdf_source: Any, display_name: str, is_stream: bool = False
    ) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte natif d'un PDF avec repli OCR par page si nécessaire."""
        import pymupdf

        doc: Optional[Any] = None
        try:
            doc = (
                pymupdf.open(stream=pdf_source, filetype="pdf")
                if is_stream
                else pymupdf.open(pdf_source)
            )
            pages: List[str] = []
            for idx in range(len(doc)):
                page = doc[idx]
                txt: str = page.get_text("text").strip()
                if len(txt) >= 30:
                    pages.append(f"--- Page {idx + 1} ---\n{txt}")
                elif self.enable_ocr:
                    pix = page.get_pixmap(dpi=150)
                    ocr_t: str = self.run_ocr_on_bytes(pix.tobytes("png")).strip()
                    if ocr_t:
                        pages.append(f"--- Page {idx + 1} (OCR) ---\n{ocr_t}")
            if not pages:
                return None, "PDF vide ou illisible"
            hdr: str = f"{'=' * 40}\nDOCUMENT PDF : {display_name}\n{'-' * 40}\n"
            return hdr + "\n\n".join(pages) + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction PDF ({exc})"
        finally:
            if doc is not None:
                doc.close()
    def extract_image(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte d'une image via RapidOCR."""
        if not self.enable_ocr:
            return None, "OCR désactivé"
        fname: str = os.path.basename(file_path)
        try:
            with open(file_path, "rb") as f_in:
                ocr_t: str = self.run_ocr_on_bytes(f_in.read()).strip()
            if not ocr_t:
                return None, "Aucun texte détecté dans l'image"
            hdr: str = f"{'=' * 40}\nIMAGE (OCR) : {fname}\n{'-' * 40}\n"
            return hdr + ocr_t + "\n\n", None
        except Exception as exc:
            return None, f"Erreur OCR image ({exc})"

    def extract_docx(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait paragraphes et tableaux d'un fichier Word .docx."""
        from docx import Document as DocxDocument

        fname: str = os.path.basename(file_path)
        try:
            doc = DocxDocument(file_path)
            lines: List[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for tbl in doc.tables:
                for row in tbl.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))
            if not lines:
                return None, "Document Word vide"
            hdr: str = f"{'=' * 40}\nDOCUMENT WORD : {fname}\n{'-' * 40}\n"
            return hdr + "\n".join(lines) + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction DOCX ({exc})"

    def extract_text_file(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Lit un fichier texte brut (.txt, .md, .csv, .log)."""
        fname: str = os.path.basename(file_path)
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_in:
                body: str = f_in.read().strip()
            if not body:
                return None, "Fichier texte vide"
            hdr: str = f"{'=' * 40}\nTEXTE : {fname}\n{'-' * 40}\n"
            return hdr + body + "\n\n", None
        except Exception as exc:
            return None, f"Erreur lecture texte ({exc})"
