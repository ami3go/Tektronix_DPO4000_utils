#!/usr/bin/env python3
"""Offline release-integrity check for built driver distributions.

Verifies, without any network or VISA access:

* at least one wheel and one sdist are present under the distribution directory;
* every ``SHA256SUMS`` recorded next to them at build time still matches the files
  (detects corruption/tampering between the build job and this check);
* wheel ``METADATA``, sdist ``PKG-INFO`` and ``pyproject.toml`` agree on name/version;
* the wheel packages the LICENSE file;
* ``docs/releases/v<version>.md`` release notes exist for that version;
* a combined deterministic manifest can be written and re-verified.

This is the logic behind the ``release_integrity`` CI job. A local run is useful for
development but is NOT evidence for the P0 release evaluator, which requires an exact-head
GitHub Actions run URL.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import re
import sys
import tarfile
from email.parser import Parser
from pathlib import Path
from zipfile import ZipFile

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "generate_release_checksums", Path(__file__).with_name("generate_release_checksums.py")
)
assert _SPEC is not None and _SPEC.loader is not None
_CHECKSUMS = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _CHECKSUMS
_SPEC.loader.exec_module(_CHECKSUMS)


def _sha256(path: Path) -> str:
    return _CHECKSUMS._sha256(path)


_SUMS_LINE = re.compile(r"^([0-9a-fA-F]{64}) [ *](.+)$")  # text "  name" or binary " *name"


def _normalise(name: str) -> str:
    return name.lower().replace("-", "_").replace(".", "_")


def verify_recorded_sums(dist: Path) -> list[str]:
    """Check every SHA256SUMS found under *dist*; paths are relative to that file."""
    problems: list[str] = []
    sums_files = sorted(dist.rglob("SHA256SUMS"))
    if not sums_files:
        problems.append("no SHA256SUMS recorded by the build job was found")
    for sums in sums_files:
        for line in sums.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            match = _SUMS_LINE.match(line.rstrip("\r"))
            if match is None:
                problems.append(f"{sums}: malformed checksum line: {line!r}")
                continue
            digest, name = match.group(1).lower(), match.group(2)
            target = (sums.parent / name).resolve()
            if not target.is_relative_to(sums.parent.resolve()):
                problems.append(f"{sums}: path escapes manifest directory: {name}")
            elif not target.is_file():
                problems.append(f"{sums}: listed file is missing: {name}")
            elif _sha256(target) != digest:
                problems.append(f"{sums}: checksum mismatch for {name}")
    return problems


def _wheel_metadata(wheel: Path) -> dict[str, str]:
    with ZipFile(wheel) as archive:
        member = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        message = Parser().parsestr(archive.read(member).decode("utf-8"))
    return {"name": message["Name"], "version": message["Version"]}


def _wheel_has_license(wheel: Path) -> bool:
    with ZipFile(wheel) as archive:
        return any(n.endswith(".dist-info/licenses/LICENSE") for n in archive.namelist())


def _sdist_metadata(sdist: Path) -> dict[str, str]:
    with tarfile.open(sdist) as archive:
        member = next(m for m in archive.getmembers() if m.name.count("/") == 1
                      and m.name.endswith("/PKG-INFO"))
        handle = archive.extractfile(member)
        assert handle is not None
        message = Parser().parsestr(handle.read().decode("utf-8"))
    return {"name": message["Name"], "version": message["Version"]}


def check_metadata(dist: Path, repo: Path) -> tuple[list[str], str | None]:
    problems: list[str] = []
    project = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    expected = {"name": _normalise(project["name"]), "version": project["version"]}
    wheels = sorted(dist.rglob("*.whl"))
    sdists = sorted(dist.rglob("*.tar.gz"))
    if not wheels:
        problems.append("no wheel found")
    if not sdists:
        problems.append("no sdist found")
    for wheel in wheels:
        if not _wheel_has_license(wheel):
            problems.append(f"{wheel.name}: LICENSE file is not packaged")
    for path, reader in [*((w, _wheel_metadata) for w in wheels),
                         *((s, _sdist_metadata) for s in sdists)]:
        meta = reader(path)
        if _normalise(meta["name"]) != expected["name"] or meta["version"] != expected["version"]:
            problems.append(
                f"{path.name}: metadata {meta['name']} {meta['version']} != pyproject "
                f"{project['name']} {project['version']}"
            )
    notes = repo / "docs" / "releases" / f"v{expected['version']}.md"
    if not notes.is_file():
        problems.append(f"release notes missing: {notes.relative_to(repo)}")
    return problems, expected["version"]


def write_and_verify_manifest(dist: Path, output: Path) -> list[str]:
    dist = dist.resolve()
    if output.resolve().is_relative_to(dist.resolve()):
        return ["manifest output must be outside the distribution directory"]
    staging = output.parent
    staging.mkdir(parents=True, exist_ok=True)
    files = [p for p in _CHECKSUMS.release_files(dist) if p.name != "SHA256SUMS"]
    lines = [f"{_sha256(p)}  {p.relative_to(dist).as_posix()}" for p in files]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    problems = []
    for line in output.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if hashlib.sha256((dist / name).read_bytes()).hexdigest() != digest:
            problems.append(f"manifest verification failed for {name}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path, help="Directory containing built distributions")
    parser.add_argument("--manifest-out", type=Path, default=Path("release-integrity/SHA256SUMS"))
    parser.add_argument("--repo", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if not args.dist.is_dir():
        print(f"FAIL: distribution directory does not exist: {args.dist}")
        return 1
    problems = verify_recorded_sums(args.dist)
    meta_problems, version = check_metadata(args.dist, args.repo)
    problems += meta_problems
    if not problems:
        problems += write_and_verify_manifest(args.dist, args.manifest_out)
    for problem in problems:
        print(f"FAIL: {problem}")
    if problems:
        return 1
    print(f"OK: release integrity verified for version {version}; manifest {args.manifest_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
