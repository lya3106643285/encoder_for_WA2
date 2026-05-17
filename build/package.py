#!/usr/bin/env python3
"""Package the encoder and decoder as standalone executables.

The produced binaries are written to ../dist and include a Python runtime via
PyInstaller, so the target machine does not need a Python installation.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
DIST_DIR = ROOT_DIR / "dist"
WORK_DIR = SCRIPT_DIR / "package-work"
SPEC_DIR = SCRIPT_DIR / "package-spec"


def require_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "PyInstaller is not installed. Install it in the build environment with:\n"
            "  python3 -m pip install pyinstaller\n"
            "Then rerun:\n"
            "  python3 build/package.py"
        ) from exc


def package_script(script: Path, name: str) -> None:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--name",
        name,
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(WORK_DIR),
        "--specpath",
        str(SPEC_DIR),
        str(script),
    ]
    subprocess.run(command, cwd=ROOT_DIR, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Package pseudo-SJIS build/debuild scripts into standalone executables."
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove previous dist/package work directories before packaging.",
    )
    args = parser.parse_args()

    require_pyinstaller()

    if args.clean:
        shutil.rmtree(DIST_DIR, ignore_errors=True)
        shutil.rmtree(WORK_DIR, ignore_errors=True)
        shutil.rmtree(SPEC_DIR, ignore_errors=True)

    package_script(SCRIPT_DIR / "build.py", "pseudo-sjis-build")
    package_script(SCRIPT_DIR / "debuild.py", "pseudo-sjis-debuild")

    print(f"Wrote standalone executables to {DIST_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
