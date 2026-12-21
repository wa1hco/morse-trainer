# SPDX-License-Identifier: GPL-3.0-or-later
"""User-facing docs stay free of shell instructions, and sources carry SPDX."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USER_DOCS = (ROOT / "README.md", ROOT / "scripts" / "README.md")

BANNED = (
    re.compile(r"PYTHONPATH"),
    re.compile(r"python3?\s+-m\b"),
    re.compile(r"(?m)^\s*export\s+[A-Za-z_][A-Za-z0-9_]*="),
    re.compile(r"environment variable", re.IGNORECASE),
    re.compile(r"(?m)^\s*\$\s+\S"),
    re.compile(r"(?m)^```(?:bash|sh|shell|console)\s*$"),
    re.compile(r"\bpip3?\s+install\b"),
    re.compile(r"\bsudo\b"),
    re.compile(r"\bapt(-get)?\s+install\b"),
)


def _user_portion(text: str) -> str:
    match = re.search(r"(?m)^#{1,3} Developer\s*$", text)
    if match is None:
        return text
    return text[: match.start()]


def test_readme_has_a_developer_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.search(r"(?m)^## Developer\s*$", text)


def test_user_docs_have_no_shell_instructions():
    for path in USER_DOCS:
        user_text = _user_portion(path.read_text(encoding="utf-8"))
        for pattern in BANNED:
            assert pattern.search(user_text) is None, f"{path.name} matches {pattern.pattern}"


def test_python_sources_carry_spdx():
    roots = (ROOT / "morse_trainer", ROOT / "tests", ROOT / "tools")
    found = False
    for base in roots:
        for path in base.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            found = True
            head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:8])
            assert "SPDX-License-Identifier: GPL-3.0-or-later" in head, path
    assert found


def test_license_is_gpl():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text
    assert "Version 3, 29 June 2007" in text
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'license = "GPL-3.0-or-later"' in project
