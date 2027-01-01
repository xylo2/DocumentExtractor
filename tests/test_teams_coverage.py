# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires dédiés à TeamsChatExtractor (.json et .vtt)."""

import json
import os
import tempfile
import unittest
from document_extractor import DocumentExtractor, ExtractorConfig
from document_extractor.teams_extractor import TeamsChatExtractor


class TestTeamsCoverage(unittest.TestCase):
    """Couvre is_teams_vtt_file, is_teams_json_payload et extract_teams_json."""

    def test_teams_conversations_list_and_vtt_guards(self) -> None:
        """Valide les exports Teams (conversations, liste plate, VTT et erreurs)."""
        self.assertTrue(
            TeamsChatExtractor.is_teams_json_payload([{"imdisplayname": "A"}])
        )
        self.assertFalse(TeamsChatExtractor.is_teams_json_payload({"other": 1}))

        with tempfile.TemporaryDirectory(prefix="test_teams_cov_") as tmp_dir:
            missing_vtt: str = os.path.join(tmp_dir, "absent.vtt")
            self.assertFalse(TeamsChatExtractor.is_teams_vtt_file(missing_vtt))

            empty_vtt: str = os.path.join(tmp_dir, "vide.vtt")
            with open(empty_vtt, "w", encoding="utf-8") as f_ev:
                f_ev.write("WEBVTT\n\n")
            txt_empty, _ = TeamsChatExtractor.extract_teams_vtt(empty_vtt)
            self.assertEqual(txt_empty, "")

            ext = DocumentExtractor(
                ExtractorConfig(enable_ocr=False, enable_audio=False)
            )
            conv_p: str = os.path.join(tmp_dir, "teams_convs.json")
            with open(conv_p, "w", encoding="utf-8") as f_tc:
                json.dump(
                    {
                        "conversations": [
                            {
                                "displayName": "Canal Projet",
                                "MessageList": [
                                    {"messageType": "ThreadActivity/AddMember"},
                                    {
                                        "messageType": "RichText/Html",
                                        "createdDateTime": "2024-11-05T10:00:00Z",
                                        "from": {
                                            "user": {
                                                "displayName": "Utilisateur_A",
                                                "email": "test1@exemple.invalid",
                                            }
                                        },
                                        "content": "<p>Message canal</p>",
                                    },
                                ],
                            }
                        ]
                    },
                    f_tc,
                )
            res_conv = ext.extract_file(conv_p)
            self.assertEqual(len(res_conv.documents), 1)
            self.assertIn("test1@exemple.invalid", res_conv.discovered_emails)

            flat_p: str = os.path.join(tmp_dir, "teams_flat.json")
            with open(flat_p, "w", encoding="utf-8") as f_fl:
                json.dump(
                    [
                        {
                            "messageType": "text",
                            "originalarrivaltime": "2024-12-01T08:00:00Z",
                            "imdisplayname": "Utilisateur_B",
                            "content": "Note directe",
                        }
                    ],
                    f_fl,
                )
            res_flat = ext.extract_file(flat_p)
            self.assertEqual(next(iter(res_flat.documents)).period, "2024-12")


if __name__ == "__main__":
    unittest.main()
