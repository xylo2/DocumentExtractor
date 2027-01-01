# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires pour ChatFileInspector, Messenger HTML et PDF joints PST."""

import json
import os
import sys
import tempfile
import types
import unittest
import pymupdf
from document_extractor import DocumentExtractor, ExtractorConfig


class TestInspectorAndHtml(unittest.TestCase):
    """Couvre inspect_chat_file, Messenger HTML, listes blanches et PST+PDF."""

    def test_messenger_html_and_all_chat_inspectors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test_insp_") as tmp_dir:
            ext = DocumentExtractor(ExtractorConfig(enable_ocr=False))
            self.assertIsNone(DocumentExtractor.inspect_chat_file(""))
            html_p: str = os.path.join(tmp_dir, "message_1.html")
            with open(html_p, "w", encoding="utf-8") as f_h:
                f_h.write(
                    "<html><head><title>Salon Test</title></head>"
                    "<body class='pam _3-95'><div>Utilisateur_A</div>"
                    "<div>12 octobre 2024</div><div>Bonjour tout le monde.</div></body></html>"
                )
            meta = DocumentExtractor.inspect_chat_file(html_p)
            self.assertIsNotNone(meta)
            assert meta is not None
            self.assertEqual(meta["platform"], "Messenger")
            res = ext.extract_file(html_p, allowed_chat_titles={"salon test"})
            self.assertEqual(len(res.documents), 1)
            res_excl = ext.extract_file(html_p, allowed_chat_titles={"autre"})
            self.assertEqual(res_excl.documents, [])

            vtt_p: str = os.path.join(tmp_dir, "reunion.vtt")
            with open(vtt_p, "w", encoding="utf-8") as f_v:
                f_v.write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<v Utilisateur_A>Salut</v>\n"
                )
            self.assertEqual(
                DocumentExtractor.inspect_chat_file(vtt_p)["platform"],
                "Microsoft Teams",
            )  # type: ignore[index]

            wa_p: str = os.path.join(tmp_dir, "_chat.txt")
            with open(wa_p, "w", encoding="utf-8") as f_w:
                f_w.write("12/06/2024, 10:00 - Utilisateur_A: Test WA\n")
            self.assertEqual(
                DocumentExtractor.inspect_chat_file(wa_p)["platform"], "WhatsApp"
            )  # type: ignore[index]

            for fn, payload, expected_plat in (
                (
                    "discord.json",
                    {
                        "guild": {"name": "Srv"},
                        "messages": [{"author": "A", "content": "Hi"}],
                    },
                    "Discord",
                ),
                (
                    "tg.json",
                    {
                        "type": "personal_chat",
                        "name": "TG",
                        "messages": [{"from": "B", "text": "Ok"}],
                    },
                    "Telegram",
                ),
                (
                    "teams.json",
                    {
                        "conversations": [],
                        "messages": [{"creator": {"name": "C"}, "text": "Yo"}],
                    },
                    "Microsoft Teams",
                ),
            ):
                jp: str = os.path.join(tmp_dir, fn)
                with open(jp, "w", encoding="utf-8") as f_j:
                    json.dump(payload, f_j)
                self.assertEqual(
                    DocumentExtractor.inspect_chat_file(jp)["platform"], expected_plat
                )  # type: ignore[index]
