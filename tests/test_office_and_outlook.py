# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires sur ODT, RTF, XLSX, PPTX, HTML, ICS, Outlook et JSON chats."""

import datetime
import json
import os
import sys
import tempfile
import types
import unittest
from odf.opendocument import OpenDocumentText
from odf.text import P
import openpyxl
from pptx import Presentation
from document_extractor import DocumentExtractor, ExtractorConfig
from document_extractor.chat_extractor import MultiPlatformChatExtractor


class TestOfficeAndOutlook(unittest.TestCase):
    """Couvre l'extraction bureautique étendue, Outlook et messageries JSON."""

    def test_odt_rtf_xlsx_pptx_html_ics_and_json_chats(self) -> None:
        """Valide ODT, RTF, XLSX, PPTX, HTML, ICS, contacts CSV et JSON chats."""
        with tempfile.TemporaryDirectory(prefix="test_off_ext_") as tmp_dir:
            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=False, enable_audio=False)
            )

            odt_p: str = os.path.join(tmp_dir, "2024-03_note.odt")
            odt_doc = OpenDocumentText()
            p_el = P(text="Contenu OpenDocument ODT.")
            odt_doc.text.addElement(p_el)
            odt_doc.save(odt_p)
            self.assertIn(
                "Contenu OpenDocument ODT.",
                next(iter(ext.extract_file(odt_p).documents)).content,
            )

            rtf_p: str = os.path.join(tmp_dir, "2024-04_lettre.rtf")
            with open(rtf_p, "w", encoding="utf-8") as f_r:
                f_r.write(r"{\rtf1\ansi Bonjour depuis RTF}")
            self.assertIn(
                "Bonjour depuis RTF",
                next(iter(ext.extract_file(rtf_p).documents)).content,
            )

            xlsx_p: str = os.path.join(tmp_dir, "2024-05_tableau.xlsx")
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Budget"
            ws.append(["Poste", "Montant"])
            ws.append(["Loyer", 850.0])
            wb.save(xlsx_p)
            self.assertIn(
                "Loyer | 850", next(iter(ext.extract_file(xlsx_p).documents)).content
            )

            pptx_p: str = os.path.join(tmp_dir, "2024-06_slides.pptx")
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = "Titre Diapo 1"
            prs.save(pptx_p)
            self.assertIn(
                "Titre Diapo 1", next(iter(ext.extract_file(pptx_p).documents)).content
            )

            html_p: str = os.path.join(tmp_dir, "2024-07_page.html")
            with open(html_p, "w", encoding="utf-8") as f_h:
                f_h.write("<html><body><p>Paragraphe HTML</p></body></html>")
            self.assertIn(
                "Paragraphe HTML",
                next(iter(ext.extract_file(html_p).documents)).content,
            )

            ics_p: str = os.path.join(tmp_dir, "2024-08_agenda.ics")
            with open(ics_p, "w", encoding="utf-8") as f_i:
                f_i.write(
                    "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Audience\nEND:VEVENT\nEND:VCALENDAR\n"
                )
            self.assertIn(
                "SUMMARY:Audience",
                next(iter(ext.extract_file(ics_p).documents)).content,
            )

            csv_c: str = os.path.join(tmp_dir, "contacts.csv")
            with open(csv_c, "w", encoding="utf-8") as f_c:
                f_c.write(
                    "First Name;Last Name;Mobile\nUtilisateur_A;Test;0600000001\n"
                )
            self.assertTrue(MultiPlatformChatExtractor.is_contact_catalog(csv_c))
            self.assertEqual(ext.extract_file(csv_c).documents, [])

            json_c: str = os.path.join(tmp_dir, "messenger.json")
            with open(json_c, "w", encoding="utf-8") as f_j:
                json.dump(
                    {
                        "messages": [
                            {
                                "sender_name": "Utilisateur_A",
                                "timestamp_ms": 1718442000000,
                                "content": "Salut JSON",
                            }
                        ]
                    },
                    f_j,
                )
            self.assertIn(
                "Salut JSON", next(iter(ext.extract_file(json_c).documents)).content
            )

    def test_outlook_msg_and_pst_with_stubs(self) -> None:
        """Valide l'extraction Outlook .msg et .pst avec stubs extract_msg et pypff."""
        fake_msg_mod = types.ModuleType("extract_msg")

        class _FakeMsg:
            def __init__(self, _p: str) -> None:
                self.sender = "test1@exemple.invalid"
                self.to = "test2@exemple.invalid"
                self.cc = ""
                self.subject = "Sujet MSG"
                self.date = "2024-09-12 14:00:00"
                self.body = "Corps du message Outlook."
                self.attachments = []

            def close(self) -> None:
                pass

        fake_msg_mod.Message = _FakeMsg  # type: ignore[attr-defined]
        fake_pff_mod = types.ModuleType("pypff")

        class _FakePstMsg:
            transport_headers = "From: test1@exemple.invalid"
            sender_name = "Utilisateur_A"
            subject = "Sujet PST"
            delivery_time = datetime.datetime(2024, 10, 5, 9, 30)
            plain_text_body = "Corps archive PST."

        class _FakeRoot:
            number_of_sub_messages = 1
            number_of_sub_folders = 0

            def get_sub_message(self, _i: int) -> _FakePstMsg:
                return _FakePstMsg()

        class _FakePstFile:
            def open(self, _p: str) -> None:
                pass

            def get_root_folder(self) -> _FakeRoot:
                return _FakeRoot()

            def close(self) -> None:
                pass

        fake_pff_mod.file = _FakePstFile  # type: ignore[attr-defined]
        sys.modules["extract_msg"] = fake_msg_mod
        sys.modules["pypff"] = fake_pff_mod
        try:
            with tempfile.TemporaryDirectory(prefix="test_out_") as tmp_dir:
                ext = DocumentExtractor(
                    ExtractorConfig(enable_ocr=False, enable_audio=False)
                )
                msg_p: str = os.path.join(tmp_dir, "courriel.msg")
                pst_p: str = os.path.join(tmp_dir, "archive.pst")
                with open(msg_p, "wb") as f1, open(pst_p, "wb") as f2:
                    f1.write(b"msg")
                    f2.write(b"pst")
                self.assertIn(
                    "Corps du message Outlook.",
                    next(iter(ext.extract_file(msg_p).documents)).content,
                )
                self.assertIn(
                    "Corps archive PST.",
                    next(iter(ext.extract_file(pst_p).documents)).content,
                )
        finally:
            sys.modules.pop("extract_msg", None)
            sys.modules.pop("pypff", None)


if __name__ == "__main__":
    unittest.main()
