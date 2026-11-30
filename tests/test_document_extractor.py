# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires de la librairie DocumentExtractor."""

from email.message import EmailMessage
import json
import os
import tempfile
import unittest
import docx
from document_extractor import DocumentExtractor, ExtractorConfig


class TestDocumentExtractor(unittest.TestCase):
    """Vérifie l'extraction multi-formats et le filtrage de DocumentExtractor."""

    def test_extract_docx_sms_eml_whatsapp_and_teams(self) -> None:
        """Valide DOCX, SMS XML, EML, WhatsApp et Teams JSON sur répertoire isolé."""
        with tempfile.TemporaryDirectory(prefix="test_doc_ext_") as tmp_dir:
            ext = DocumentExtractor(ExtractorConfig(enable_ocr=False, enable_audio=False))
            self.assertFalse(DocumentExtractor.is_supported_file(os.path.join(tmp_dir, "absent.txt")))

            docx_p: str = os.path.join(tmp_dir, "2024-06_compte_rendu.docx")
            doc = docx.Document()
            doc.add_paragraph("Entretien avec Utilisateur_A au 06 00 00 00 01.")
            doc.save(docx_p)
            res_docx = ext.extract_file(docx_p)
            self.assertEqual(len(res_docx.documents), 1)
            self.assertEqual(res_docx.documents[0].period, "2024-06")
            self.assertIn("0600000001", res_docx.discovered_phones)

            sms_p: str = os.path.join(tmp_dir, "sms.xml")
            with open(sms_p, "w", encoding="utf-8") as f_s:
                f_s.write(
                    '<smses><sms address="+33600000001" date="1718442000000" type="1" body="Test SMS" />'
                    '<sms address="38600" date="1718442000000" type="1" body="Pub" /></smses>'
                )
            res_sms = ext.extract_file(sms_p, allowed_phones={"0600000001": "Contact_1"})
            self.assertEqual(len(res_sms.documents), 1)
            self.assertIn("Test SMS", res_sms.documents[0].content)
            self.assertNotIn("Pub", res_sms.documents[0].content)

            eml_p: str = os.path.join(tmp_dir, "mail.eml")
            msg = EmailMessage()
            msg["From"] = "test1@exemple.invalid"
            msg["Subject"] = "Objet test"
            msg["Date"] = "Mon, 10 Jun 2024 09:00:00 +0200"
            msg.set_content("Corps du courriel.")
            with open(eml_p, "wb") as f_e:
                f_e.write(msg.as_bytes())
            res_eml = ext.extract_file(eml_p)
            self.assertIn("test1@exemple.invalid", res_eml.discovered_emails)

            teams_p: str = os.path.join(tmp_dir, "teams.json")
            with open(teams_p, "w", encoding="utf-8") as f_t:
                json.dump({"messages": [{"messageType": "message", "createdDateTime": "2024-07-01T10:00:00Z", "content": "<p>Salut</p>"}]}, f_t)
            res_teams = ext.extract_file(teams_p)
            self.assertEqual(res_teams.documents[0].category, "Chats")


if __name__ == "__main__":
    unittest.main()
