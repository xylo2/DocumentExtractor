# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Décodage et nettoyage des adresses internes Exchange (IMCEAEX / IMCEAX400)."""

import re
from typing import Optional, Tuple

_RE_IMCEA_LOCAL = re.compile(r"^imcea(?:ex|x400)-(.+)$", re.I)
_RE_CN_RECIPIENT = re.compile(r"_cn=recipients_cn=(?:[0-9a-f]{32})?(.+)$", re.I)
_RE_HEX_ESCAPE = re.compile(r"\+([0-9a-f]{2})", re.I)


def is_exchange_technical_address(email_addr: str) -> bool:
    """Indique si l'adresse est un identifiant technique Exchange interne."""
    low: str = (email_addr or "").strip().lower()
    if "@" not in low:
        return False
    local, domain = low.split("@", 1)
    if local.startswith(("imceaex-", "imceax400-")):
        return True
    return domain.endswith(".prod.outlook.com") and "_cn=" in local


def decode_exchange_display_name(email_addr: str) -> str:
    """Extrait le nom lisible d'une adresse IMCEAEX/IMCEAX400 (sinon '')."""
    low: str = (email_addr or "").strip()
    if "@" not in low:
        return ""
    local, _ = low.split("@", 1)
    m_loc = _RE_IMCEA_LOCAL.match(local)
    if not m_loc:
        return ""
    body: str = m_loc.group(1)
    m_cn = _RE_CN_RECIPIENT.search(body)
    raw_name: str = m_cn.group(1) if m_cn else body.rsplit("_", 1)[-1]
    decoded: str = _RE_HEX_ESCAPE.sub(
        lambda m: bytes.fromhex(m.group(1)).decode("latin-1", errors="ignore"),
        raw_name,
    )
    cleaned: str = " ".join(decoded.replace("_", " ").split()).strip(" -.")
    if not cleaned or any(ch.isdigit() for ch in cleaned):
        return ""
    return " ".join(
        part.capitalize() if part.islower() or part.isupper() else part
        for part in cleaned.split()
    )


def resolve_exchange_contact(
    email_addr: str, display_name: str = ""
) -> Tuple[str, str, bool]:
    """Retourne (adresse_canonique, nom_affiché, est_technique_exchange)."""
    norm_mail: str = (email_addr or "").strip().lower()
    disp: str = " ".join((display_name or "").split()).strip()
    if not is_exchange_technical_address(norm_mail):
        return norm_mail, disp, False
    decoded_name: str = decode_exchange_display_name(norm_mail)
    best_name: str = decoded_name or (
        "" if is_exchange_technical_address(disp) else disp
    )
    return norm_mail, best_name, True
