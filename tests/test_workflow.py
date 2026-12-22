# SPDX-License-Identifier: GPL-3.0-or-later
"""The GitHub Actions workflow publishes v* releases without a git checkout."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _job_block(text: str, name: str) -> str:
    match = re.search(rf"(?m)^  {re.escape(name)}:\n(.*?)(?=^  \S|\Z)", text, re.S)
    assert match is not None, f"missing job {name}"
    return match.group(0)


def test_ci_runs_on_push_and_pull_request():
    text = _workflow_text()
    assert re.search(r"(?m)^on:\s*$", text)
    assert re.search(r"(?m)^  push:\s*$", text)
    assert re.search(r"(?m)^  pull_request:\s*$", text)
    assert "windows-exe:" in text
    test_job = _job_block(text, "test")
    windows_job = _job_block(text, "windows-exe")
    assert "startsWith(github.ref, 'refs/tags/v')" not in test_job
    assert "startsWith(github.ref, 'refs/tags/v')" not in windows_job


def test_release_job_targets_the_github_repository():
    release = _job_block(_workflow_text(), "release")
    assert "if: startsWith(github.ref, 'refs/tags/v')" in release
    assert "needs: windows-exe" in release
    assert re.search(r"(?m)^    permissions:\n      contents: write\s*$", release)
    assert "GH_TOKEN: ${{ github.token }}" in release
    assert "GH_REPO: ${{ github.repository }}" in release
    assert "gh release view" in release
    assert "gh release upload" in release
    assert "gh release create" in release
    assert "dist/MorseTrainer.exe" in release
    assert "dist/MorseTrainer.exe.sha256" in release
    assert "actions/checkout" not in release
