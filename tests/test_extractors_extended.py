# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests métier sur le filtrage négatif, MBOX, textes bruts et nettoyage."""

from email.message import EmailMessage
import mailbox
import os
import tempfile
import unittest
from document_extractor import DocumentExtractor, ExtractorConfig
from document_extractor.chat_extractor import MultiPlatformChatExtractor
from document_extractor.sms_extractor import SmsXmlExtractor
from document_extractor.text_cleaning import TextCleaningUtils


class TestExtractorsExtended(unittest.TestCase):
    """Vérifie le filtrage négatif, les archives MBOX et les cas limites."""

    def test_negative_filtering_on_emails_and_whatsapp(self) -> None:
        """Vérifie que les expéditeurs hors liste blanche sont strictement ignorés."""
        with tempfile.TemporaryDirectory(prefix="test_neg_filt_") as tmp_dir:
            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=False, enable_audio=False)
            )

            mbox_p: str = os.path.join(tmp_dir, "archive.mbox")
            mb = mailbox.mbox(mbox_p)
            for sender, body in (
                ("autorise@exemple.invalid", "Message pertinent à conserver."),
                ("indesirable@exemple.invalid", "Spam hors périmètre à exclure."),
            ):
                msg = EmailMessage()
                msg["From"] = sender
                msg["Date"] = "Wed, 15 May 2024 10:30:00 +0200"
                msg.set_content(body)
                mb.add(msg)
            mb.close()

            res_mb = ext.extract_file(
                mbox_p, allowed_emails={"autorise@exemple.invalid"}
            )
            self.assertEqual(len(res_mb.documents), 1)
            content_mb: str = next(iter(res_mb.documents)).content
            self.assertIn("Message pertinent à conserver.", content_mb)
            self.assertNotIn("Spam hors périmètre", content_mb)

            wa_p: str = os.path.join(tmp_dir, "discussion.txt")
            with open(wa_p, "w", encoding="utf-8") as f_w:
                f_w.write(
                    "12/06/2024, 10:00 - Utilisateur_A: Bonjour\n"
                    "12/06/2024, 10:01 - Intrus_Externe: Message ignoré\n"
                )
            res_wa = ext.extract_file(wa_p, allowed_chat_names={"utilisateur_a"})
            content_wa: str = next(iter(res_wa.documents)).content
            self.assertIn("Utilisateur_A : Bonjour", content_wa)
            self.assertNotIn("Intrus_Externe", content_wa)

    def test_text_cleaning_periods_and_empty_documents(self) -> None:
        """Valide le nettoyage mojibake, les périodes FR et les fichiers vides."""
        self.assertEqual(TextCleaningUtils.clean_text(""), "")
        self.assertEqual(
            TextCleaningUtils.clean_text("RÃ©union Ã  10h"), "Réunion à 10h"
        )
        self.assertEqual(
            TextCleaningUtils.detect_period("Acte du 12 octobre 2024"), "2024-10"
        )
        self.assertEqual(
            TextCleaningUtils.detect_period("Note du 14/06/2023"), "2023-06"
        )
        self.assertIsNone(TextCleaningUtils.detect_period("Texte sans date"))
        self.assertEqual(TextCleaningUtils.resolve_period("Sans date"), "Date_Inconnue")
        self.assertEqual(
            SmsXmlExtractor.normalize_phone("0032470123456"), "+32470123456"
        )
        self.assertEqual(
            MultiPlatformChatExtractor._ts_to_period(1718442000000), "2024-06"
        )

        with tempfile.TemporaryDirectory(prefix="test_doc_txt_") as tmp_dir:
            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=False, enable_audio=False)
            )
            with self.assertRaises(FileNotFoundError):
                ext.extract_file(os.path.join(tmp_dir, "introuvable.txt"))

            txt_p: str = os.path.join(tmp_dir, "2024-08_note.txt")
            with open(txt_p, "w", encoding="utf-8") as f_txt:
                f_txt.write("Note simple avec test1@exemple.invalid et 06 11 22 33 44.")
            self.assertTrue(DocumentExtractor.is_supported_file(txt_p))
            res_txt = ext.extract_file(txt_p)
            self.assertEqual(next(iter(res_txt.documents)).category, "Documents")

            empty_p: str = os.path.join(tmp_dir, "vide.txt")
            with open(empty_p, "w", encoding="utf-8") as f_emp:
                f_emp.write("   ")
            self.assertTrue(ext.extract_file(empty_p).warnings)


if __name__ == "__main__":
    unittest.main()
