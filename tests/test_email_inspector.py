# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires de l'inspection rapide d'archives e-mails et filtrage par objet."""

from email.message import EmailMessage
import mailbox
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from document_extractor import DocumentExtractor
from document_extractor.email_inspector import EmailArchiveInspector


class TestEmailInspector(unittest.TestCase):
    """Vérifie le regroupement par fil normalisé et l'extraction des contacts."""

    def test_mbox_inspection_and_subject_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            mbox_path = os.path.join(tmp_dir, "archive.mbox")
            box = mailbox.mbox(mbox_path)
            try:
                m1 = EmailMessage()
                m1["From"] = "Alice Martin <alice@exemple.test>"
                m1["To"] = "Bob <bob@exemple.test>"
                m1["Subject"] = "Contrat Projet Alpha"
                m1["Date"] = "Mon, 12 Jan 2026 10:00:00 +0100"
                m1.set_content("Premier message.")
                box.add(m1)

                m2 = EmailMessage()
                m2["From"] = "Bob <bob@exemple.test>"
                m2["To"] = "alice@exemple.test"
                m2["Subject"] = "Re: Fwd: Contrat Projet Alpha"
                m2["Date"] = "Tue, 13 Jan 2026 11:00:00 +0100"
                m2.set_content("Réponse sur le contrat.")
                box.add(m2)

                m3 = EmailMessage()
                m3["From"] = "newsletter@promo.test"
                m3["To"] = "alice@exemple.test"
                m3["Subject"] = "Offre commerciale"
                m3["Date"] = "Wed, 14 Jan 2026 12:00:00 +0100"
                m3.set_content("Publicité à ignorer.")
                box.add(m3)
            finally:
                box.close()

            meta = DocumentExtractor.inspect_email_archive(mbox_path)
            self.assertIsNotNone(meta)
            assert meta is not None
            self.assertEqual(meta["total_messages"], 3)
            self.assertEqual(meta["contacts"]["alice@exemple.test"], "Alice Martin")
            self.assertEqual(len(meta["threads"]), 2)
            self.assertEqual(meta["threads"][0]["title"], "Contrat Projet Alpha")
            self.assertEqual(meta["threads"][0]["count"], 2)

            extractor = DocumentExtractor()
            res = extractor.extract_file(
                mbox_path, allowed_email_subjects={"contrat projet alpha"}
            )
            self.assertEqual(len(res.documents), 1)
            self.assertIn("Premier message.", res.documents[0].content)
            self.assertNotIn("Publicité à ignorer.", res.documents[0].content)

    def test_pst_inspection_with_mocked_pypff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            pst_path = os.path.join(tmp_dir, "outlook.pst")
            with open(pst_path, "wb") as f_out:
                f_out.write(b"!BDN")

            fake_msg = SimpleNamespace(
                transport_headers="From: Claire Dupont <claire@cabinet.test>\r\nTo: moi@exemple.test",
                sender_name="Claire Dupont",
                subject="TR: Audience du 15 mars",
                number_of_attachments=0,
            )
            fake_root = SimpleNamespace(
                number_of_sub_messages=1,
                get_sub_message=lambda _i: fake_msg,
                number_of_sub_folders=0,
            )
            fake_pst = SimpleNamespace(
                open=lambda _p: None,
                get_root_folder=lambda: fake_root,
                close=lambda: None,
            )
            fake_pypff = SimpleNamespace(file=lambda: fake_pst)
            with patch.dict(sys.modules, {"pypff": fake_pypff}):
                meta = EmailArchiveInspector.inspect_email_archive(pst_path)
            self.assertIsNotNone(meta)
            assert meta is not None
            self.assertEqual(meta["contacts"]["claire@cabinet.test"], "Claire Dupont")
            self.assertEqual(meta["threads"][0]["title"], "Audience du 15 mars")


if __name__ == "__main__":
    unittest.main()
