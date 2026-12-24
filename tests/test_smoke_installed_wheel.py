from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "smoke_installed_wheel.py"
SPEC = importlib.util.spec_from_file_location("smoke_installed_wheel", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_rejects_non_wheel_and_missing_paths(tmp_path: Path) -> None:
    sdist = tmp_path / "pkg-1.0.tar.gz"
    sdist.write_bytes(b"x")
    with pytest.raises(SystemExit, match="not a wheel"):
        MODULE.main([str(sdist)])
    with pytest.raises(SystemExit, match="not a wheel"):
        MODULE.main([str(tmp_path / "missing.whl")])


def test_requires_exactly_one_argument() -> None:
    with pytest.raises(SystemExit):
        MODULE.main([])
