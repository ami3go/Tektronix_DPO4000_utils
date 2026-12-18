# Current State

**Current repository snapshot (2026-10-26):** the working candidate is Python
package **0.9.0rc4**, a release candidate and **not** a hardware-qualified stable
release. Software implementations of A14, A15, A16, A18, A20, A21, A22.1
four-channel Live View, A25, Automation A1–A12, Logger L1–L14, and the P0 release
guards are merged. BUS decoding and certain A14 leaves remain capability-limited.
Exact-head four-channel USB/TCPIP HIL, reviewed performance baselines, and the
24-hour physical soak remain **qualification pending**; software tests are not proof
of hardware qualification.

See the [README feature matrix](README.md#full-feature-status-matrix),
[A22.1 task](docs/a22-four-channel-live-view-task.md), and
[v0.9.0 draft release notes](docs/releases/v0.9.0.md).

## Repository split (2026-12-18)

The PySide6 desktop GUI (DPO4000 Desk) has been moved to the separate
**[dpo4desk](https://github.com/ami3go/dpo4desk)** repository. This
repository now contains only the reusable driver, automation, logger,
MCP server, headless job runner, and CLI tools.

The driver must not import PySide6, own SCPI commands, implement GUI
widgets, or reference `gui_qt` or `gui` modules. The `dpo4desk` package
depends on `dpo4000-utils>=0.9.0rc4`.

## Desktop architecture (introduced in v0.8.0, moved to dpo4desk)

The v0.8.0 architecture provides one desktop frontend: **DPO4000 Desk**,
implemented with PySide6 in the [dpo4desk](https://github.com/ami3go/dpo4desk) repository.

The reusable `dpo4000_utils` driver owns instrument communication and behavior.
The launched desktop application uses one serialized, worker-owned DPO4054/VISA
session by default and completes instrument operations asynchronously through
Qt callbacks.

Decoded BUS transaction extraction remains explicitly capability-gated until a programmer-manual command path is qualified on real DPO4000 hardware. BUS configuration support does not imply decoded transaction export support.

Release builds use `constraints-release.txt` and publish the resolved Python dependency set with their artifacts so a shipped binary has an auditable build environment.
