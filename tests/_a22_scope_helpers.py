"""Shared offline scripted scope helpers for A22 regression tests.

``ScriptedScope`` answers the SCPI that the waveform driver issues and mimics
the DPO4000 behaviours that caused real field failures:

* a source that is not displayed never answers ``WFMOUTPRE:NR_PT?`` (error 2244),
  which only surfaces as a VISA timeout;
* ``DATA:STOP`` echoes the request while ``NR_PT`` is clamped to the record.
"""
from __future__ import annotations

from dpo4000_utils.waveform import WaveformMixin


class ScriptedScope:
    def __init__(self, record_length: int = 100_000, displayed=(1,)):
        self.record_length = record_length
        self.displayed = set(displayed)
        self.source = "CH1"
        self.start = 1
        self.stop = record_length
        self.log: list[str] = []
        self.vscale = {1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}  # V/div; drives YMULT
        self.hscale = "200.0E-6"
        # None -> a realistic combined reply; a string overrides it (e.g. garbage).
        self.combined_reply: str | None = None

    def combined(self) -> str:
        """Headerless WFMOUTPRE? as the DPO4054 sends it, extras included."""
        return (
            f'2;16;BIN;RI;MSB;"{self.source.title()}, DC coupling, 1.000V/div, '
            f'200.0us/div, {self._points()} points, Hi Res mode";{self._points()};Y;LINEA;'
            f'"s";1.0E-6;-9.0E-4;0;"V";{self._ymult()};0.0E+0;0.0E+0;TIM;ANALOG;0.0E+0;0.0E+0;0.0E+0'
        )

    def _ymult(self) -> str:
        return repr(0.01 * self.vscale[int(self.source[2:])])

    def setting_queries(self) -> list[str]:
        return [c for c in self.log if c.startswith(("HOR:", "ACQ:")) or (
            c.startswith("CH") and c.split(":")[-1] in ("SCALE?", "POSITION?", "OFFSET?"))]

    def preamble_queries(self) -> list[str]:
        return [c for c in self.log if c.startswith("WFMOUTPRE")]

    # -- SCPI surface used by dpo4000_utils.waveform --------------------------
    def write(self, command: str) -> None:
        self.log.append(command)
        name, _, value = command.partition(" ")
        if name == "DATA:SOURCE":
            self.source = value
        elif name == "DATA:START":
            self.start = int(value)
        elif name == "DATA:STOP":
            self.stop = int(value)  # the scope echoes the request, unclamped

    def _points(self) -> int:
        return min(self.stop, self.record_length) - self.start + 1

    def query(self, command: str) -> str:
        self.log.append(command)
        if command.startswith("HOR:SCALE"):
            return self.hscale
        if command in ("HOR:RECORDLENGTH?", "HOR:DELAY:TIME?", "ACQ:MODE?"):
            return {"HOR:RECORDLENGTH?": str(self.record_length),
                    "HOR:DELAY:TIME?": "0.0E+0", "ACQ:MODE?": "HIR"}[command]
        if command.startswith("CH") and command.split(":")[1] in ("SCALE?", "POSITION?", "OFFSET?"):
            channel = int(command[2])
            return {"SCALE?": repr(self.vscale[channel]), "POSITION?": "0.0",
                    "OFFSET?": "0.0"}[command.split(":")[1]]
        if command.startswith("SELECT:CH"):
            return "1" if int(command[9]) in self.displayed else "0"
        if command.startswith("WFMOUTPRE") and int(self.source[2:]) not in self.displayed:
            raise TimeoutError("VI_ERROR_TMO: Timeout expired before operation completed.")
        if command == "WFMOUTPRE?":
            return self.combined() if self.combined_reply is None else self.combined_reply
        table = {
            "DATA:START?": str(self.start), "DATA:STOP?": str(self.stop),
            "WFMOUTPRE:BYT_NR?": "2", "WFMOUTPRE:ENCDG?": "BIN",
            "WFMOUTPRE:BN_FMT?": "RI", "WFMOUTPRE:BYT_OR?": "MSB",
            "WFMOUTPRE:NR_PT?": str(self._points()), "WFMOUTPRE:PT_FMT?": "Y",
            "WFMOUTPRE:XUNIT?": "s", "WFMOUTPRE:XINCR?": "1.0E-6",
            "WFMOUTPRE:XZERO?": "-9.0E-4", "WFMOUTPRE:PT_OFF?": "0",
            "WFMOUTPRE:YUNIT?": "V", "WFMOUTPRE:YMULT?": self._ymult(),
            "WFMOUTPRE:YOFF?": "0.0", "WFMOUTPRE:YZERO?": "0.0",
        }
        if command in table:
            return table[command]
        if command.endswith(":LABEL?"):
            return '""'
        raise AssertionError(f"unscripted query {command!r}")

    def query_binary_values(self, command, *, container, data_points, **kwargs):
        self.log.append(command)
        values = [i % 100 for i in range(self._points())]
        if kwargs.get("datatype") == "B":  # raw block: big-endian int16, as the scope sends it
            assert container is bytes and data_points == 2 * len(values)
            return b"".join(v.to_bytes(2, "big", signed=True) for v in values)
        return container(values)

    def curve_reads(self) -> int:
        return self.log.count("CURVE?")


class Driver(WaveformMixin):
    """Just enough of the public driver: the mixin plus ensure_connected()."""

    def __init__(self, scope: ScriptedScope):
        self.scope = scope

    def ensure_connected(self):
        return self.scope
