# DPO4000 Desk

DPO4000 Desk is a PySide6 desktop GUI for Tektronix DPO4000-family oscilloscopes,
developed around the DPO4054. It acts as a presentation/orchestration layer over
the [dpo4000-utils](https://github.com/ami3go/Tektronix_DPO4000_utils) driver API.

## Architecture

```text
DPO4000 Desk (PySide6)
        |
        +-- composition controllers / serialized scope worker
        +-- A15 RecipeSequencer
        +-- A16 RuleEngine (local, no instrument I/O)
        +-- A21 Scientific Export (NPZ / DPOZ)
        +-- A22.1 Four-Channel Live View (one-in-flight, latest-group)
        |
        v
dpo4000-utils public driver API
        |
        v
PyVISA / VISA backend / oscilloscope
```

The GUI owns presentation/orchestration concerns: dialogs, destination paths,
generated filenames, preview rendering, widget state, preferences, logging,
keyboard shortcuts, and asynchronous worker dispatch. Instrument behavior
belongs in the reusable `dpo4000-utils` driver.

## Installation

```bash
pip install dpo4desk
```

This installs `dpo4000-desk` console script and pulls in `dpo4000-utils` and
`PySide6` as required dependencies.

For development:

```bash
pip install -e ".[dev]"
```

## Features

- USB/VISA and Ethernet VISA resources with a worker-owned retained session.
- Advanced A-trigger configuration, Sequence/B-trigger controls.
- A15 Test Recipe / Sequencer with versioned JSON recipes.
- A16 Pass/Fail Rule Engine with rule-set editing and result projection.
- A22.1 Four-Channel Live View with selectable CH1–CH4 traces.
- A21 Scientific Export with NPZ and DPOZ archives.
- Automation and Logger workflows.
- PNG screen capture with preview and clipboard copy.
- Waveform export to CSV.
- Scope setup save/restore through JSON.
- Full channel, MATH, REF, BUS, and measurement configuration.

## Driver Boundary

DPO4000 Desk must not:

- access `DPO4000Scope.scope` directly;
- issue SCPI through the underlying PyVISA object;
- parse hardcopy byte streams;
- implement setup JSON restore logic;
- implement waveform acquisition/CSV/scientific-transfer protocol logic;
- configure raw VISA timeout or line termination itself.

Instrument behavior belongs in the reusable `dpo4000-utils` driver API.