# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Extracteur pour PDF (natif + OCR), images, bureautique, HTML et ICS."""

import os
import re
from typing import Any, Callable, List, Optional, Tuple
from document_extractor.text_cleaning import TextCleaningUtils

ProgressCallback = Callable[[int, int], None]


class OfficeAndDocumentExtractor:
    """Extrait le texte des documents bureautiques, PDF, images et agendas."""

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
            from rapidocr import RapidOCR

            self._ocr_engine = RapidOCR()
        return self._ocr_engine

    def run_ocr_on_bytes(self, image_bytes: bytes) -> str:
        """Exécute l'OCR sur un tampon binaire d'image."""
        engine = self.ocr_engine
        if not engine:
            return ""
        raw_out = engine(image_bytes)
        if not raw_out:
            return ""
        txts = getattr(raw_out, "txts", None)
        if txts is not None:
            return "\n".join(str(t) for t in txts if t)
        items = raw_out[0] if isinstance(raw_out, tuple) else raw_out
        if not items:
            return ""
        lines: List[str] = []
        for item in items:
            if isinstance(item, str):
                lines.append(item)
            elif isinstance(item, (list, tuple)) and len(item) > 1:
                lines.append(str(next(iter(item[1:]))))
        return "\n".join(lines)

    def extract_pdf(
        self,
        pdf_source: Any,
        display_name: str,
        is_stream: bool = False,
        on_progress: Optional[ProgressCallback] = None,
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
            total_pages: int = len(doc)
            for idx in range(total_pages):
                if on_progress is not None:
                    on_progress(idx + 1, total_pages)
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
            lines: List[str] = [
                p.text.strip() for p in doc.paragraphs if p.text.strip()
            ]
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

    def extract_odt(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte d'un document OpenDocument .odt."""
        from odf import teletype
        from odf.opendocument import load as load_odf
        from odf.text import P

        fname: str = os.path.basename(file_path)
        try:
            doc = load_odf(file_path)
            lines: List[str] = []
            for p_node in doc.getElementsByType(P):
                txt: str = teletype.extractText(p_node).strip()
                if txt:
                    lines.append(txt)
            if not lines:
                return None, "Document ODT vide"
            hdr: str = f"{'=' * 40}\nDOCUMENT ODT : {fname}\n{'-' * 40}\n"
            return hdr + "\n".join(lines) + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction ODT ({exc})"

    def extract_rtf(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte d'un fichier .rtf."""
        from striprtf.striprtf import rtf_to_text

        fname: str = os.path.basename(file_path)
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_in:
                raw: str = f_in.read()
            txt: str = rtf_to_text(raw).strip()
            if not txt:
                return None, "Document RTF vide"
            hdr: str = f"{'=' * 40}\nDOCUMENT RTF : {fname}\n{'-' * 40}\n"
            return hdr + txt + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction RTF ({exc})"

    def extract_xlsx(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait les feuilles non vides d'un classeur Excel .xlsx."""
        import openpyxl

        fname: str = os.path.basename(file_path)
        try:
            wb = openpyxl.load_workbook(file_path, data_only=True)
            sheets: List[str] = []
            for name in wb.sheetnames:
                rows: List[str] = []
                for row in wb[name].iter_rows(values_only=True):
                    vals: List[str] = [
                        str(int(v))
                        if isinstance(v, float) and v.is_integer()
                        else str(v or "").strip()
                        for v in row
                    ]
                    if any(vals):
                        rows.append(" | ".join(vals))
                if rows:
                    sheets.append(f"--- Feuille : {name} ---\n" + "\n".join(rows))
            wb.close()
            if not sheets:
                return None, "Classeur Excel vide"
            hdr: str = f"{'=' * 40}\nCLASSEUR EXCEL : {fname}\n{'-' * 40}\n"
            return hdr + "\n\n".join(sheets) + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction XLSX ({exc})"

    def extract_pptx(self, file_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte des diapositives d'une présentation .pptx."""
        from pptx import Presentation

        fname: str = os.path.basename(file_path)
        try:
            prs = Presentation(file_path)
            slides: List[str] = []
            for idx, slide in enumerate(prs.slides, start=1):
                lines: List[str] = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and str(shape.text).strip():
                        lines.append(str(shape.text).strip())
                if lines:
                    slides.append(f"--- Diapositive {idx} ---\n" + "\n".join(lines))
            if not slides:
                return None, "Présentation PowerPoint vide"
            hdr: str = f"{'=' * 40}\nPRÉSENTATION PPTX : {fname}\n{'-' * 40}\n"
            return hdr + "\n\n".join(slides) + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction PPTX ({exc})"

    def extract_html_or_ics(
        self, file_path: str, is_ics: bool = False
    ) -> Tuple[Optional[str], Optional[str]]:
        """Extrait le texte d'une page HTML ou d'un agenda iCalendar .ics."""
        fname: str = os.path.basename(file_path)
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f_in:
                raw: str = f_in.read()
            if is_ics:
                events: List[str] = []
                for blk in re.findall(r"(?is)BEGIN:VEVENT(.*?)END:VEVENT", raw):
                    lines: List[str] = [
                        ln.strip() for ln in blk.splitlines() if ln.strip()
                    ]
                    if lines:
                        events.append("\n".join(lines))
                body: str = "\n---\n".join(events).strip()
                label: str = "AGENDA ICS"
            else:
                body = TextCleaningUtils.html_to_plain_text(raw)
                label = "PAGE HTML"
            if not body:
                return None, f"{label} vide"
            hdr: str = f"{'=' * 40}\n{label} : {fname}\n{'-' * 40}\n"
            return hdr + body + "\n\n", None
        except Exception as exc:
            return None, f"Erreur extraction {fname} ({exc})"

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
