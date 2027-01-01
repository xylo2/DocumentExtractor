# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires de la détection et du nettoyage des métadonnées cachées."""

import os
import shutil
import tempfile
import unittest
import docx
from PIL import Image
import pymupdf
from document_extractor import MetadataCleaner


class TestMetadataCleaner(unittest.TestCase):
    """Vérifie l'inspection et le nettoyage EXIF/GPS, Word (.docx) et PDF."""

    def setUp(self) -> None:
        """Prépare un répertoire temporaire."""
        self.tmp_root: str = tempfile.mkdtemp(prefix="test_doc_meta_")

    def tearDown(self) -> None:
        """Supprime le répertoire temporaire."""
        shutil.rmtree(self.tmp_root, ignore_errors=True)

    def test_inspect_and_clean_images(self) -> None:
        """Vérifie la détection et la purge EXIF/GPS sur JPG et PNG."""
        jpg_src: str = os.path.join(self.tmp_root, "photo.jpg")
        img = Image.new("RGB", (32, 32), (100, 140, 200))
        exif = img.getexif()
        exif[271] = "CameraTest"
        exif[34853] = {1: "N", 2: (48.0, 51.0, 0.0)}
        img.save(jpg_src, format="JPEG", exif=exif)

        img_info = MetadataCleaner.inspect_file(jpg_src)
        self.assertTrue(any("EXIF" in f for f in img_info["findings"]))
        self.assertIn("Coordonnées GPS", img_info["findings"])

        jpg_clean: str = os.path.join(self.tmp_root, "photo_clean.jpg")
        self.assertTrue(MetadataCleaner.clean_file(jpg_src, jpg_clean))
        self.assertEqual(MetadataCleaner.inspect_file(jpg_clean)["findings"], [])

        png_src: str = os.path.join(self.tmp_root, "capture.png")
        img.save(png_src, format="PNG", exif=exif)
        self.assertTrue(MetadataCleaner.inspect_file(png_src)["findings"])
        png_clean: str = os.path.join(self.tmp_root, "capture_clean.png")
        self.assertTrue(MetadataCleaner.clean_file(png_src, png_clean))
        self.assertEqual(MetadataCleaner.inspect_file(png_clean)["findings"], [])

    def test_inspect_and_clean_docx_and_pdf(self) -> None:
        """Vérifie la détection et la purge des métadonnées sur DOCX, PDF et TXT."""
        docx_src: str = os.path.join(self.tmp_root, "note.docx")
        doc = docx.Document()
        doc.core_properties.author = "Utilisateur_A"
        doc.core_properties.last_modified_by = "Editeur_Test"
        p = doc.add_paragraph("Contenu de test.")
        ins_el = docx.oxml.OxmlElement("w:ins")
        ins_el.set(docx.oxml.ns.qn("w:id"), "1")
        p._p.append(ins_el)
        del_el = docx.oxml.OxmlElement("w:del")
        del_el.set(docx.oxml.ns.qn("w:id"), "2")
        p._p.append(del_el)
        doc.save(docx_src)

        docx_info = MetadataCleaner.inspect_file(docx_src)
        self.assertTrue(any("Auteur" in f for f in docx_info["findings"]))
        self.assertIn("Suivi des modifications (révisions)", docx_info["findings"])
        docx_clean: str = os.path.join(self.tmp_root, "note_clean.docx")
        self.assertTrue(MetadataCleaner.clean_file(docx_src, docx_clean))
        self.assertEqual(MetadataCleaner.inspect_file(docx_clean)["findings"], [])
        cleaned_doc = docx.Document(docx_clean)
        self.assertEqual(next(iter(cleaned_doc.paragraphs)).text, "Contenu de test.")

        pdf_src: str = os.path.join(self.tmp_root, "piece.pdf")
        pdf_doc = pymupdf.open()
        pdf_doc.new_page().insert_text((72, 72), "Texte PDF")
        pdf_doc.set_metadata({"author": "Utilisateur_A", "title": "Confidentiel"})
        pdf_doc.save(pdf_src)
        pdf_doc.close()

        pdf_info = MetadataCleaner.inspect_file(pdf_src)
        self.assertTrue(any("Auteur" in f for f in pdf_info["findings"]))
        pdf_clean: str = os.path.join(self.tmp_root, "piece_clean.pdf")
        self.assertTrue(MetadataCleaner.clean_file(pdf_src, pdf_clean))
        self.assertEqual(MetadataCleaner.inspect_file(pdf_clean)["findings"], [])

        txt_src: str = os.path.join(self.tmp_root, "brut.txt")
        with open(txt_src, "w", encoding="utf-8") as f_txt:
            f_txt.write("Texte brut")
        self.assertEqual(MetadataCleaner.inspect_file(txt_src)["findings"], [])
        self.assertFalse(
            MetadataCleaner.clean_file(
                txt_src, os.path.join(self.tmp_root, "brut_out.txt")
            )
        )
        self.assertEqual(
            MetadataCleaner.inspect_file(os.path.join(self.tmp_root, "absent.pdf"))[
                "findings"
            ],
            [],
        )

    def test_corrupted_files_and_directory_name_collisions(self) -> None:
        """Vérifie le repli sur fichiers corrompus et les collisions de noms."""
        src_dir: str = os.path.join(self.tmp_root, "sources")
        extra_dir: str = os.path.join(self.tmp_root, "extra")
        os.makedirs(src_dir, exist_ok=True)
        os.makedirs(extra_dir, exist_ok=True)

        for ext in (".jpg", ".docx", ".pdf"):
            bad_p: str = os.path.join(self.tmp_root, f"corrompu{ext}")
            with open(bad_p, "wb") as f_bad:
                f_bad.write(b"contenu invalide")
            self.assertEqual(MetadataCleaner.inspect_file(bad_p)["findings"], [])
            self.assertFalse(
                MetadataCleaner.clean_file(
                    bad_p, os.path.join(self.tmp_root, f"out{ext}")
                )
            )

        for target_p, author_val in (
            (os.path.join(src_dir, "piece.pdf"), "Auteur_A"),
            (os.path.join(extra_dir, "piece.pdf"), "Auteur_B"),
        ):
            d = pymupdf.open()
            d.new_page().insert_text((72, 72), "Test")
            d.set_metadata({"author": author_val})
            d.save(target_p)
            d.close()

        out_dir: str = os.path.join(self.tmp_root, "propres")
        nb_tot, nb_cl, _ = MetadataCleaner.clean_directory_copies(
            src_dir, out_dir, extra_files=[os.path.join(extra_dir, "piece.pdf")]
        )
        self.assertEqual((nb_tot, nb_cl), (2, 2))
        self.assertIn("propre_piece_2.pdf", os.listdir(out_dir))
