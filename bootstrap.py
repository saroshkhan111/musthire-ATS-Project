from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
LOCK_FILE = PROJECT_ROOT / "requirements.lock.txt"


def get_project_python() -> Path:
    if os.name == "nt":
        return PROJECT_ROOT / "venv" / "Scripts" / "python.exe"
    return PROJECT_ROOT / "venv" / "bin" / "python"


def main() -> int:
    if not LOCK_FILE.exists():
        print(f"Lock file not found: {LOCK_FILE}")
        return 1

    project_python = get_project_python()
    current_python = Path(sys.executable).resolve()

    # Prefer the project's virtualenv to avoid installing globally by mistake.
    target_python = project_python if project_python.exists() else current_python

    cmd = [str(target_python), "-m", "pip", "install", "-r", str(LOCK_FILE)]
    print(f"Installing locked dependencies using: {target_python}")
    print(f"Command: {' '.join(cmd)}")

    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
