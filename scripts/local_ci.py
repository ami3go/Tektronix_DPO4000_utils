#!/usr/bin/env python3
"""Run the offline jobs of .github/workflows/tests.yml locally in a throwaway venv.

Mirrors: lint, pytest, package (wheel/sdist build + clean-venv smoke), release_integrity and
r0_offline_batch. It does not touch hardware and cannot reproduce the hosted Windows job.
A local pass is not a substitute for the exact-head hosted run that the P0 evaluator requires.

Usage: python scripts/local_ci.py [--jobs lint,pytest,package,release_integrity,r0] [--keep]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALL_JOBS = ("lint", "pytest", "package", "release_integrity", "r0")


def _bin(env: Path, name: str) -> str:
    return str(env / ("Scripts" if sys.platform == "win32" else "bin") / name)


def _run(*cmd: str, cwd: Path = ROOT) -> None:
    print(f"$ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", default=",".join(ALL_JOBS))
    parser.add_argument("--keep", action="store_true", help="keep the temporary work directory")
    args = parser.parse_args(argv)
    jobs = [j.strip() for j in args.jobs.split(",") if j.strip()]
    unknown = sorted(set(jobs) - set(ALL_JOBS))
    if unknown:
        parser.error(f"unknown jobs: {unknown}; choose from {ALL_JOBS}")

    work = Path(tempfile.mkdtemp(prefix="dpo-local-ci-"))
    results: dict[str, str] = {}
    try:
        env = work / "venv"
        venv.EnvBuilder(with_pip=True).create(env)
        py = _bin(env, "python")
        _run(py, "-m", "pip", "install", "--quiet", "--upgrade", "pip", "build", "twine")
        _run(py, "-m", "pip", "install", "--quiet", "-e", ".[dev]")
        steps = {
            "lint": lambda: _run(
                _bin(env, "ruff"), "check", "dpo4000_utils", "tests", "scripts", "tektronix_utils.py"
            ),
            "pytest": lambda: _run(py, "-m", "pytest", "-q"),
            "package": lambda: (
                shutil.rmtree(work / "dist", ignore_errors=True),
                _run(py, "-m", "build", "--outdir", str(work / "dist")),
                _run(py, "-m", "twine", "check", *map(str, (work / "dist").glob("*"))),
                _run(py, "scripts/smoke_installed_wheel.py",
                     *map(str, (work / "dist").glob("*.whl"))),
                _write_sums(work / "dist"),
            ),
            "release_integrity": lambda: _run(
                py, "scripts/check_release_integrity.py", str(work / "dist"),
                "--manifest-out", str(work / "release-integrity" / "SHA256SUMS"),
            ),
            "r0": lambda: _run(
                py, "scripts/run_regression_batch.py", "--hardware", "skip", "--all-tests",
                "--summary", str(work / "r0-regression.json"),
            ),
        }
        if "release_integrity" in jobs and "package" not in jobs:
            jobs.insert(jobs.index("release_integrity"), "package")
        for job in jobs:
            print(f"\n=== {job} ===", flush=True)
            try:
                steps[job]()
                results[job] = "PASS"
            except subprocess.CalledProcessError as exc:
                results[job] = f"FAIL (exit {exc.returncode})"
                break
    finally:
        if args.keep:
            print(f"work directory kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    print("\nLocal CI summary (offline, no hardware):")
    for job in jobs:
        print(f"  {job}: {results.get(job, 'NOT RUN')}")
    return 0 if all(v == "PASS" for v in results.values()) and len(results) == len(jobs) else 1


def _write_sums(dist: Path) -> None:
    import hashlib

    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
        for p in sorted(dist.iterdir())
        if p.name != "SHA256SUMS"
    ]
    (dist / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
