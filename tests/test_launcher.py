# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop launch checks: a healthy install must not ask for a password."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "scripts" / "common.sh"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32",
    reason="Desktop launcher tests use bash and a Unix PATH",
)


def _write_exec(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _stub_admin_tools(bindir: Path, log: Path) -> None:
    bindir.mkdir(parents=True, exist_ok=True)
    for name in ("pkexec", "apt-get"):
        _write_exec(
            bindir / name,
            "#!/usr/bin/env bash\n"
            f'printf "%s\\n" "{name} $*" >>"{log}"\n'
            "exit 99\n",
        )


def _fake_project(tmp_path: Path, *, version: str = "1.0.0", imports_ok: bool = True) -> Path:
    project = tmp_path / "Morse Trainer"
    (project / "morse_trainer").mkdir(parents=True)
    (project / "morse_trainer" / "__init__.py").write_text(
        f'__version__ = "{version}"\n',
        encoding="utf-8",
    )
    (project / "scripts").mkdir()
    (project / "scripts" / "common.sh").write_text(COMMON.read_text(encoding="utf-8"), encoding="utf-8")
    launcher = (ROOT / "scripts" / "morse-trainer").read_text(encoding="utf-8")
    _write_exec(project / "scripts" / "morse-trainer", launcher)
    installer = (ROOT / "scripts" / "install-desktop.sh").read_text(encoding="utf-8")
    _write_exec(project / "scripts" / "install-desktop.sh", installer)
    resources = project / "morse_trainer" / "resources"
    resources.mkdir()
    (resources / "morse-trainer.png").write_bytes(
        (ROOT / "morse_trainer" / "resources" / "morse-trainer.png").read_bytes()
    )
    venv_python = project / ".venv" / "bin" / "python"
    status = "0" if imports_ok else "1"
    _write_exec(
        venv_python,
        "#!/usr/bin/env bash\n"
        'if [[ "${1:-}" == "-c" ]]; then\n'
        f"  exit {status}\n"
        "fi\n"
        "exit 0\n",
    )
    _write_exec(
        project / ".venv" / "bin" / "morse-trainer",
        "#!/usr/bin/env bash\n"
        'printf "started\\n" > "$(dirname "$0")/started"\n',
    )
    (project / ".venv" / ".morse-trainer-stamp").write_text(f"{version}\n", encoding="utf-8")
    return project


def _bash(script: str, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        ["bash", "-c", script],
        check=False,
        capture_output=True,
        text=True,
        env=merged,
    )


def test_healthy_venv_does_not_invoke_pkexec_or_apt_get(tmp_path: Path):
    project = _fake_project(tmp_path)
    bindir = tmp_path / "bin"
    log = tmp_path / "admin.log"
    _stub_admin_tools(bindir, log)
    result = _bash(
        f'set -euo pipefail; source "{project}/scripts/common.sh"; setup_environment "{project}"',
        env={"PATH": f"{bindir}:/usr/bin:/bin"},
    )
    assert result.returncode == 0, result.stderr
    assert not log.exists()


def test_desktop_launcher_starts_without_pkexec_when_venv_is_healthy(tmp_path: Path):
    project = _fake_project(tmp_path)
    bindir = tmp_path / "bin"
    log = tmp_path / "admin.log"
    _stub_admin_tools(bindir, log)
    result = _bash(
        f'"{project}/scripts/morse-trainer"',
        env={"PATH": f"{bindir}:/usr/bin:/bin"},
    )
    assert result.returncode == 0, result.stderr
    assert (project / ".venv" / "bin" / "started").read_text(encoding="utf-8") == "started\n"
    assert not log.exists()


def test_install_desktop_does_not_pkexec_when_venv_is_healthy(tmp_path: Path):
    project = _fake_project(tmp_path)
    bindir = tmp_path / "bin"
    log = tmp_path / "admin.log"
    home = tmp_path / "home"
    home.mkdir()
    _stub_admin_tools(bindir, log)
    result = _bash(
        f'"{project}/scripts/install-desktop.sh"',
        env={
            "PATH": f"{bindir}:/usr/bin:/bin",
            "HOME": str(home),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
        },
    )
    assert result.returncode == 0, result.stderr
    assert (home / ".local" / "share" / "applications" / "morse-trainer.desktop").is_file()
    assert not log.exists()


def test_portaudio_detection_works_without_sbin_on_path():
    result = _bash(
        f'set -euo pipefail; source "{COMMON}"; portaudio_present',
        env={"PATH": "/usr/bin:/bin"},
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_missing_zenity_alone_does_not_invoke_pkexec(tmp_path: Path):
    bindir = tmp_path / "bin"
    log = tmp_path / "admin.log"
    _stub_admin_tools(bindir, log)
    _write_exec(
        bindir / "python3",
        "#!/usr/bin/env bash\n"
        'if [[ "${1:-}" == "-c" ]]; then\n'
        "  exit 0\n"
        "fi\n"
        "exit 0\n",
    )
    # Keep bash on PATH, but leave out /usr/bin so zenity cannot appear.
    # apt-get is present so the package check does not return early.
    result = _bash(
        f'set -euo pipefail; source "{COMMON}"; ensure_system_packages',
        env={"PATH": f"{bindir}:/bin"},
    )
    assert result.returncode == 0, result.stderr
    assert not log.exists()


def test_launchers_only_reach_pkexec_through_setup_environment():
    for name in ("morse-trainer", "install-desktop.sh", "morse-trainer.command"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "pkexec" not in text
        assert "apt-get" not in text
        assert "setup_environment" in text
