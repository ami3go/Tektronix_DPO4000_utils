"""Install a built wheel into a clean venv and smoke-test it without VISA hardware.

Usage: python scripts/smoke_installed_wheel.py dist/dpo4000_utils-*.whl

Runs from a temporary directory with ``python -I`` so the repository checkout
cannot shadow the installed package.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import venv
from pathlib import Path


def _venv_python(root: Path) -> Path:
    return root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def _run(*cmd: str, cwd: Path) -> str:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"FAIL: {' '.join(cmd)}\n{result.stdout}{result.stderr}")
    return result.stdout


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    wheel = Path(argv[0]).resolve()
    if wheel.suffix != ".whl" or not wheel.is_file():
        raise SystemExit(f"not a wheel file: {wheel}")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        env_dir = work / "venv"
        venv.EnvBuilder(with_pip=True).create(env_dir)
        python = str(_venv_python(env_dir))
        _run(python, "-m", "pip", "install", "--quiet", str(wheel), cwd=work)
        out = _run(
            python, "-I", "-c",
            "import dpo4000_utils, tektronix_utils; print(dpo4000_utils.__file__)",
            cwd=work,
        )
        if "site-packages" not in out:
            raise SystemExit(f"FAIL: package not imported from site-packages: {out}")
        _run(python, "-I", "-m", "dpo4000_utils.job_runner", "--help", cwd=work)
    print(f"OK: {wheel.name} installs and imports from a clean venv (no VISA hardware used)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
