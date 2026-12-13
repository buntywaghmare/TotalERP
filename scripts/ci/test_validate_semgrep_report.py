"""Negative & positive tests exercising the real CI Semgrep report validator."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_semgrep_report as mod  # noqa: E402


def _setup_scope(tmp_path: Path, count: int = 2) -> list[str]:
    files: list[str] = []
    app_dir = tmp_path / "backend" / "app"
    app_dir.mkdir(parents=True)
    for i in range(count):
        f = app_dir / f"m{i}.py"
        f.write_text("x = 1\n", encoding="utf-8")
        files.append(f"backend/app/m{i}.py")
    return sorted(files)


def _write_report(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_validator_passes_clean_complete_report(tmp_path: Path) -> None:
    files = _setup_scope(tmp_path, count=2)
    rp = _write_report(
        tmp_path / "semgrep.json",
        {"results": [], "errors": [], "paths": {"scanned": files}},
    )
    summary = mod.validate_report(rp, root_dir=tmp_path, expected_count=2)
    assert summary == {
        "json_valid": True,
        "results": 0,
        "errors": 0,
        "scanned": 2,
        "files_on_disk": 2,
        "ignored": 0,
    }


def test_validator_fails_on_findings(tmp_path: Path) -> None:
    files = _setup_scope(tmp_path, count=2)
    rp = _write_report(
        tmp_path / "semgrep.json",
        {"results": [{"check_id": "rule.1"}], "errors": [], "paths": {"scanned": files}},
    )
    try:
        mod.validate_report(rp, root_dir=tmp_path, expected_count=2)
        raise AssertionError("Expected ValueError on findings")
    except ValueError as exc:
        assert "finding" in str(exc)


def test_validator_fails_on_errors(tmp_path: Path) -> None:
    files = _setup_scope(tmp_path, count=2)
    rp = _write_report(
        tmp_path / "semgrep.json",
        {"results": [], "errors": [{"message": "boom"}], "paths": {"scanned": files}},
    )
    try:
        mod.validate_report(rp, root_dir=tmp_path, expected_count=2)
        raise AssertionError("Expected ValueError on errors")
    except ValueError as exc:
        assert "error" in str(exc)


def test_validator_fails_on_ignored_file(tmp_path: Path) -> None:
    files = _setup_scope(tmp_path, count=2)
    rp = _write_report(
        tmp_path / "semgrep.json",
        {"results": [], "errors": [], "paths": {"scanned": files[:1]}},
    )
    try:
        mod.validate_report(rp, root_dir=tmp_path, expected_count=2)
        raise AssertionError("Expected ValueError on ignored file")
    except ValueError as exc:
        assert "ignored" in str(exc)


def test_validator_fails_on_wrong_expected_count(tmp_path: Path) -> None:
    files = _setup_scope(tmp_path, count=2)
    rp = _write_report(
        tmp_path / "semgrep.json",
        {"results": [], "errors": [], "paths": {"scanned": files}},
    )
    try:
        mod.validate_report(rp, root_dir=tmp_path, expected_count=26)
        raise AssertionError("Expected ValueError on wrong expected count")
    except ValueError as exc:
        assert "Expected 26" in str(exc)


def test_validator_fails_on_malformed_schema_and_missing_file(tmp_path: Path) -> None:
    rp = _write_report(tmp_path / "bad.json", {"results": []})
    for bad in (rp, tmp_path / "missing.json"):
        try:
            mod.validate_report(bad, root_dir=tmp_path, expected_count=2)
            raise AssertionError(f"Expected ValueError for {bad}")
        except ValueError:
            pass
