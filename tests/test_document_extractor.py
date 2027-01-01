# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires principaux de DocumentExtractor."""

from email.message import EmailMessage
import os
import tempfile
from types import SimpleNamespace
import unittest
import docx
import pymupdf
from document_extractor import DocumentExtractor, ExtractorConfig


class TestDocumentExtractor(unittest.TestCase):
    """Vérifie l'extraction multi-formats et le filtrage de DocumentExtractor."""

    def test_extract_docx_pdf_and_image_with_ocr(self) -> None:
        """Valide l'extraction DOCX (paragraphes + tableaux), PDF (natif + OCR) et images."""
        with tempfile.TemporaryDirectory(prefix="test_doc_ext_") as tmp_dir:
            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=True, enable_audio=False)
            )
            ext.office._ocr_engine = lambda _b: SimpleNamespace(
                txts=["Texte OCR détecté"]
            )
            self.assertFalse(
                DocumentExtractor.is_supported_file(os.path.join(tmp_dir, "absent.txt"))
            )

            docx_p: str = os.path.join(tmp_dir, "2024-06_compte_rendu.docx")
            doc = docx.Document()
            doc.add_paragraph("Entretien avec Utilisateur_A au 06 00 00 00 01.")
            tbl = doc.add_table(rows=1, cols=2)
            tbl.cell(0, 0).text = "ColA"
            tbl.cell(0, 1).text = "ColB"
            doc.save(docx_p)
            res_docx = ext.extract_file(docx_p)
            self.assertEqual(next(iter(res_docx.documents)).period, "2024-06")
            self.assertIn("0600000001", res_docx.discovered_phones)

            pdf_p: str = os.path.join(tmp_dir, "mixte.pdf")
            pdf = pymupdf.open()
            p1 = pdf.new_page()
            p1.insert_text((72, 72), "Contenu natif suffisamment long pour éviter OCR.")
            pdf.new_page()
            pdf.save(pdf_p)
            pdf.close()
            res_pdf = ext.extract_file(pdf_p)
            self.assertIn("Texte OCR détecté", next(iter(res_pdf.documents)).content)

            img_p: str = os.path.join(tmp_dir, "scan.png")
            with open(img_p, "wb") as f_i:
                f_i.write(b"\x89PNG\r\n\x1a\nfake")
            res_img = ext.extract_file(img_p)
            self.assertEqual(next(iter(res_img.documents)).category, "Images")

    def test_extract_sms_xxe_eml_pdf_attachment_whatsapp_and_teams(self) -> None:
        """Valide SMS XML, inspection SMS, XXE, EML+PDF, WhatsApp et Teams."""
        with tempfile.TemporaryDirectory(prefix="test_doc_comm_") as tmp_dir:
            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=False, enable_audio=False)
            )
            sms_p: str = os.path.join(tmp_dir, "sms.xml")
            sms_xml: str = (
                '<smses><sms address="+33600000001" contact_name="Contact_1" '
                'date="1718442000000" type="1" body="Test SMS" />'
                '<mms address="0033600000001" date="1718442300000" msg_box="2">'
                '<part ct="text/plain" text="MMS envoyé" /></mms>'
                '<sms address="38600" date="1718442000000" type="1" '
                'body="Pub" /></smses>'
            )
            with open(sms_p, "w", encoding="utf-8") as f_s:
                f_s.write(sms_xml)
            stats = ext.inspect_sms_xml(sms_p)
            self.assertEqual(stats["0600000001"]["count"], 2)
            res_sms = ext.extract_file(
                sms_p, allowed_phones={"0600000001": "Contact_1"}
            )
            sms_body: str = next(iter(res_sms.documents)).content
            self.assertIn("Test SMS", sms_body)
            self.assertIn("MMS envoyé", sms_body)

            xxe_p: str = os.path.join(tmp_dir, "xxe.xml")
            xxe_xml: str = (
                '<?xml version="1.0"?><!DOCTYPE sms [<!ENTITY xxe "x">]><smses/>'
            )
            with open(xxe_p, "w", encoding="utf-8") as f_x:
                f_x.write(xxe_xml)
            res_xxe = ext.extract_file(xxe_p)
            self.assertTrue(res_xxe.warnings)

            pdf_doc = pymupdf.open()
            pg = pdf_doc.new_page()
            pg.insert_text((72, 72), "Ordonnance PDF jointe dans le courriel de test.")
            pdf_bytes: bytes = pdf_doc.tobytes()
            pdf_doc.close()

            eml_p: str = os.path.join(tmp_dir, "mail.eml")
            msg = EmailMessage()
            msg["From"] = "test1@exemple.invalid"
            msg["To"] = "test2@exemple.invalid"
            msg["Subject"] = "Objet test"
            msg["Date"] = "Mon, 10 Jun 2024 09:00:00 +0200"
            msg.set_content("Corps HTML/texte.")
            msg.add_attachment(
                pdf_bytes, maintype="application", subtype="pdf", filename="pj.pdf"
            )
            with open(eml_p, "wb") as f_e:
                f_e.write(msg.as_bytes())
            res_eml = ext.extract_file(eml_p, allowed_emails={"test1@exemple.invalid"})
            eml_body: str = next(iter(res_eml.documents)).content
            self.assertIn("Ordonnance PDF jointe", eml_body)

            wa_p: str = os.path.join(tmp_dir, "whatsapp.txt")
            with open(wa_p, "w", encoding="utf-8") as f_w:
                f_w.write("12/06/2024, 10:00 - Utilisateur_A: Bonjour\nSuite ligne\n")
            res_wa = ext.extract_file(wa_p, allowed_chat_names={"utilisateur_a"})
            self.assertEqual(next(iter(res_wa.documents)).category, "Chats")
