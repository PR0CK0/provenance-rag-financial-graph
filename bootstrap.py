#!/usr/bin/env python3
"""One-command, cross-platform setup. Uses only the stdlib `venv` (no conda).

    python bootstrap.py

Creates ./.venv, installs the project + deps, and writes a frozen
requirements.txt lock so the exact environment is reproducible on any machine.
"""
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"


def venv_python(v: Path) -> Path:
    if os.name == "nt":
        return v / "Scripts" / "python.exe"
    return v / "bin" / "python"


def main() -> None:
    if not VENV.exists():
        print(f"creating venv at {VENV} ...")
        venv.EnvBuilder(with_pip=True).create(VENV)
    py = str(venv_python(VENV))
    subprocess.check_call([py, "-m", "pip", "install", "-q", "--upgrade", "pip"])
    print("installing provrag + dependencies ...")
    subprocess.check_call([py, "-m", "pip", "install", "-q", "-e", ".[dev]"])
    # freeze an exact lock for the colleague
    freeze = subprocess.check_output([py, "-m", "pip", "freeze", "--exclude-editable"])
    (ROOT / "requirements.txt").write_bytes(freeze)
    print("\nready.")
    print(f"  activate:  source {VENV}/bin/activate   (Windows: .venv\\Scripts\\activate)")
    print("  run:       python -m provrag.extract")


if __name__ == "__main__":
    main()
