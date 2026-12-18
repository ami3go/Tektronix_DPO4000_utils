"""A22 hardware qualification helper and workflow safety contracts."""
from pathlib import Path
from runpy import run_path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_hil_data_snapshot_and_restore_with_synthetic_session():
    hil = run_path(str(ROOT / "tests/hardware/test_a22_live_stream_hardware.py"))
    initial = {
        "SOURCE": "CH2", "START": "11", "STOP": "1000",
        "WIDTH": "1", "ENCDG": "RIBINARY",
    }

    class Session:
        def __init__(self):
            self.values = dict(initial)
            self.writes = []

        def query(self, command):
            return self.values[command.removeprefix("DATA:").removesuffix("?")]

        def write(self, command):
            key, value = command.split(" ", 1)
            self.writes.append(command)
            self.values[key.removeprefix("DATA:")] = value

    session = Session()

    class Scope:
        def ensure_connected(self):
            return session

    scope = Scope()
    assert hil["_data_setup"](scope) == initial
    session.values.update({"SOURCE": "CH1", "START": "1", "WIDTH": "2"})
    assert hil["_restore_data_setup"](scope, initial)
    assert hil["_data_setup"](scope) == initial
    assert len(session.writes) == 6


def test_hil_setup_rejects_untrusted_instrument_response_before_restore():
    hil = run_path(str(ROOT / "tests/hardware/test_a22_live_stream_hardware.py"))

    class Scope:
        def ensure_connected(self):
            return self

        def query(self, command):
            if command == "DATA:SOURCE?":
                return "CH1;*RST"
            return "1"

    with pytest.raises(AssertionError, match="Unsafe or missing"):
        hil["_data_setup"](Scope())


def test_hil_workflow_must_be_reversible_write_not_read_only():
    workflow = (ROOT / ".github/workflows/a22-hil-qualification.yml").read_text(
        encoding="utf-8"
    )
    assert "DPO4000_A22_REVERSIBLE_WRITES" in workflow
    assert "DPO4000_A22_EXCLUSIVE" in workflow
    assert "DPO4000_A22_RESTORE_APPROVED" in workflow
    assert "read-only-hil:" not in workflow
