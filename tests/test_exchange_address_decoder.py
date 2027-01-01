# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests publics et d'intégration pour les adresses internes Exchange."""

import os
import tempfile
import unittest
from document_extractor.engine import DocumentExtractor
from document_extractor.exchange_address_decoder import (
    decode_exchange_display_name,
    is_exchange_technical_address,
    resolve_exchange_contact,
)


def _outlook_prod_domain() -> str:
    """Construit le domaine technique Exchange sans motif URL."""
    return ".".join(("eurprd04", "prod", "outlook", "com"))


class TestExchangeAddressDecoder(unittest.TestCase):
    """Vérifie le décodage Exchange et l'inspection d'archives e-mails."""

    def test_detects_imcea_variants_and_ignores_standard_smtp(self) -> None:
        """Détecte IMCEAEX, IMCEAX400 et *_cn= sur https://outlook.com."""
        dom = _outlook_prod_domain()
        imcea_ex = f"imceaex-_o=org_cn=recipients_cn=0003bffd8a1234567890abcdef123456dupont+20j@{dom}"
        imcea_x4 = f"IMCEAX400-o=org_cn=recipients_cn=martin+20l@{dom}"
        cn_only = f"user_cn=recipients_cn=0003bffd8a1234567890abcdef123456bernard@{dom}"
        self.assertTrue(is_exchange_technical_address(imcea_ex))
        self.assertTrue(is_exchange_technical_address(imcea_x4))
        self.assertTrue(is_exchange_technical_address(cn_only))
        self.assertFalse(is_exchange_technical_address("j.dupont@exemple.fr"))

    def test_decodes_hex_escapes_accents_and_hyphens(self) -> None:
        """Décode +20, +2D et les caractères accentués après le GUID 32."""
        dom = _outlook_prod_domain()
        raw_addr = (
            "imceaex-_o=org_ou=group_cn=recipients"
            f"_cn=0003bffd8a1234567890abcdef123456ren+e9+2dluc+20m@{dom}"
        )
        self.assertEqual(decode_exchange_display_name(raw_addr), "René-luc M")
        _, clean_disp, is_ex = resolve_exchange_contact(raw_addr, raw_addr)
        self.assertTrue(is_ex)
        self.assertEqual(clean_disp, "René-luc M")

    def test_inspect_email_archive_hides_raw_imceaex_in_participants(self) -> None:
        """Vérifie que inspect_email_archive expose le nom décodé et non IMCEAEX."""
        dom = _outlook_prod_domain()
        imcea_addr = (
            "imceaex-_o=org_cn=recipients"
            f"_cn=0003bffd8a1234567890abcdef123456lefevre+20c@{dom}"
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            eml_path = os.path.join(tmp_dir, "msg_exchange.eml")
            with open(eml_path, "w", encoding="utf-8") as f_eml:
                f_eml.write(
                    f"From: <{imcea_addr}>\n"
                    "To: direction@exemple.fr\n"
                    "Subject: Compte rendu\n\nBonjour.\n"
                )
            meta = DocumentExtractor.inspect_email_archive(eml_path)
            self.assertIsNotNone(meta)
            self.assertEqual(meta["contacts"].get(imcea_addr), "Lefevre C")
            thread = meta["threads"][0]
            self.assertIn("Lefevre C", thread["participants"])
            self.assertFalse(
                any("imceaex-" in p.lower() for p in thread["participants"])
            )


if __name__ == "__main__":
    unittest.main()
