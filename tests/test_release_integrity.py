from __future__ import annotations

import hashlib
import importlib.util
import io
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_release_integrity.py"
_SPEC = importlib.util.spec_from_file_location("check_release_integrity", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = MODULE
_SPEC.loader.exec_module(MODULE)

META = "Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"


def _make_repo(tmp_path: Path, version: str = "1.2.3", notes: bool = True) -> Path:
    repo = tmp_path / "repo"
    (repo / "docs" / "releases").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        f'[project]\nname = "dpo4000-utils"\nversion = "{version}"\n', encoding="utf-8"
    )
    if notes:
        (repo / "docs" / "releases" / f"v{version}.md").write_text("notes\n", encoding="utf-8")
    return repo


def _make_dist(
    tmp_path: Path, version: str = "1.2.3", sums: bool = True, license_file: bool = True
) -> Path:
    dist = tmp_path / "dist"
    dist.mkdir()
    meta = META.format(name="dpo4000_utils", version=version).encode()
    with ZipFile(dist / f"dpo4000_utils-{version}-py3-none-any.whl", "w") as archive:
        archive.writestr(f"dpo4000_utils-{version}.dist-info/METADATA", meta)
        if license_file:
            archive.writestr(f"dpo4000_utils-{version}.dist-info/licenses/LICENSE", b"GPL")
    with tarfile.open(dist / f"dpo4000_utils-{version}.tar.gz", "w:gz") as archive:
        info = tarfile.TarInfo(f"dpo4000_utils-{version}/PKG-INFO")
        info.size = len(meta)
        archive.addfile(info, io.BytesIO(meta))
    if sums:
        lines = [
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
            for p in sorted(dist.iterdir())
        ]
        (dist / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dist


def _run(tmp_path: Path, repo: Path, dist: Path) -> int:
    return MODULE.main([str(dist), "--repo", str(repo),
                        "--manifest-out", str(tmp_path / "out" / "SHA256SUMS")])


def test_valid_release_passes_and_writes_manifest(tmp_path: Path, capsys) -> None:
    assert _run(tmp_path, _make_repo(tmp_path), _make_dist(tmp_path)) == 0
    manifest = (tmp_path / "out" / "SHA256SUMS").read_text(encoding="utf-8")
    assert "dpo4000_utils-1.2.3.tar.gz" in manifest
    assert "OK: release integrity verified" in capsys.readouterr().out


def test_tampered_artifact_fails(tmp_path: Path, capsys) -> None:
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path)
    with (dist / "dpo4000_utils-1.2.3.tar.gz").open("ab") as handle:
        handle.write(b"x")
    assert _run(tmp_path, repo, dist) == 1
    assert "checksum mismatch" in capsys.readouterr().out


def test_missing_recorded_checksums_fails(tmp_path: Path, capsys) -> None:
    assert _run(tmp_path, _make_repo(tmp_path), _make_dist(tmp_path, sums=False)) == 1
    assert "no SHA256SUMS" in capsys.readouterr().out


def test_version_mismatch_with_pyproject_fails(tmp_path: Path, capsys) -> None:
    repo = _make_repo(tmp_path, version="1.2.4")
    assert _run(tmp_path, repo, _make_dist(tmp_path, version="1.2.3")) == 1
    assert "!= pyproject" in capsys.readouterr().out


def test_missing_release_notes_fails(tmp_path: Path, capsys) -> None:
    assert _run(tmp_path, _make_repo(tmp_path, notes=False), _make_dist(tmp_path)) == 1
    assert "release notes missing" in capsys.readouterr().out


def test_missing_sdist_fails(tmp_path: Path, capsys) -> None:
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path, sums=False)
    (dist / "dpo4000_utils-1.2.3.tar.gz").unlink()
    assert _run(tmp_path, repo, dist) == 1
    assert "no sdist found" in capsys.readouterr().out


def test_path_escaping_manifest_entry_is_rejected(tmp_path: Path, capsys) -> None:
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path)
    with (dist / "SHA256SUMS").open("a", encoding="utf-8") as handle:
        handle.write(f"{'0' * 64}  ../repo/pyproject.toml\n")
    assert _run(tmp_path, repo, dist) == 1
    assert "escapes manifest directory" in capsys.readouterr().out


def test_missing_dist_directory_fails(tmp_path: Path) -> None:
    assert _run(tmp_path, _make_repo(tmp_path), tmp_path / "nope") == 1


@pytest.mark.parametrize("name", ["dpo4000-utils", "DPO4000.Utils", "dpo4000_utils"])
def test_name_normalisation(name: str) -> None:
    assert MODULE._normalise(name) == "dpo4000_utils"


def test_binary_mode_and_crlf_checksum_lines_are_accepted(tmp_path: Path) -> None:
    """Git Bash sha256sum on Windows writes 'hash *name' lines."""
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path)
    lines = (dist / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    converted = [line.replace("  ", " *", 1) for line in lines]
    (dist / "SHA256SUMS").write_bytes(("\r\n".join(converted) + "\r\n").encode())
    assert _run(tmp_path, repo, dist) == 0


def test_malformed_checksum_line_fails(tmp_path: Path, capsys) -> None:
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path)
    with (dist / "SHA256SUMS").open("a", encoding="utf-8") as handle:
        handle.write("not-a-checksum-line\n")
    assert _run(tmp_path, repo, dist) == 1
    assert "malformed checksum line" in capsys.readouterr().out


def test_relative_paths_as_used_by_ci(tmp_path: Path, monkeypatch) -> None:
    repo, dist = _make_repo(tmp_path), _make_dist(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert MODULE.main([dist.name, "--repo", str(repo),
                        "--manifest-out", "release-integrity/SHA256SUMS"]) == 0
    assert (tmp_path / "release-integrity" / "SHA256SUMS").is_file()


def test_wheel_without_license_file_fails(tmp_path: Path, capsys) -> None:
    repo = _make_repo(tmp_path)
    assert _run(tmp_path, repo, _make_dist(tmp_path, license_file=False)) == 1
    assert "LICENSE file is not packaged" in capsys.readouterr().out
