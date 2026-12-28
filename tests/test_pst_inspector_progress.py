# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Tests unitaires du suivi progressif d'inventaire et lecture PST/OST."""

import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from document_extractor.email_inspector import EmailArchiveInspector  # noqa: E402


class _FakePstMessage:
    """Message PST factice minimal."""

    def __init__(self, label: str, idx: int) -> None:
        self.subject = f"Sujet {label} {idx}"
        self.sender_name = "Alice Martin"
        self.transport_headers = (
            f"From: Alice <alice{idx}@example.org>\r\n"
            f"To: Bob <bob@example.org>\r\n"
        )


class _FakePstFolder:
    """Dossier PST factice hiérarchique."""

    def __init__(
        self, label: str, msg_count: int, sub_folders: list | None = None
    ) -> None:
        self._msgs = [_FakePstMessage(label, i) for i in range(msg_count)]
        self._subs = list(sub_folders or [])
        self.number_of_sub_messages = len(self._msgs)
        self.number_of_sub_folders = len(self._subs)

    def get_sub_message(self, idx: int) -> _FakePstMessage:
        return self._msgs[idx]

    def get_sub_folder(self, idx: int) -> "_FakePstFolder":
        return self._subs[idx]


class TestPstInspectorProgress(unittest.TestCase):
    """Vérifie les événements d'inventaire et de lecture d'une archive PST."""

    def test_pst_inventory_and_message_progress_callbacks(self) -> None:
        """L'inventaire émet un total négatif puis la lecture émet cur/total."""
        sub = _FakePstFolder("inbox", msg_count=3)
        root = _FakePstFolder("root", msg_count=2, sub_folders=[sub])
        fake_pypff = types.SimpleNamespace(
            file=lambda: types.SimpleNamespace(
                open=lambda _p: None,
                get_root_folder=lambda: root,
                close=lambda: None,
            )
        )
        events: list[tuple[int, int]] = []
        with tempfile.TemporaryDirectory() as tmp_d:
            pst_path = os.path.join(tmp_d, "archive_2025.pst")
            with open(pst_path, "wb") as f_out:
                f_out.write(b"fake-pst")
            with patch.dict(sys.modules, {"pypff": fake_pypff}):
                meta = EmailArchiveInspector.inspect_email_archive(
                    pst_path, on_progress=lambda c, t=0: events.append((c, t))
                )
        self.assertIsNotNone(meta)
        assert meta is not None
        self.assertEqual(meta["total_messages"], 5)
        self.assertEqual(len(meta["threads"]), 5)
        self.assertTrue(any(c == 0 and t < 0 for c, t in events))
        self.assertIn((1, 5), events)
        self.assertEqual(events[-1], (5, 5))


if __name__ == "__main__":
    unittest.main()
