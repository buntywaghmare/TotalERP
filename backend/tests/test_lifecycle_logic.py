"""Failure-injection unit tests for the 001D-A6 disposable PG18 lifecycle contract.

Verifies state transitions, manifest retention on cleanup failure, process-liveness
gating, and strict shared-5432 snapshot validation offline without touching any DB.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pytest


@dataclass(frozen=True)
class SnapshotResult:
    exit_code_roles: int
    roles_output: str
    exit_code_mems: int
    mems_output: str


def evaluate_snapshot_comparison(
    before: SnapshotResult | None,
    after: SnapshotResult | None,
) -> str:
    if before is None:
        return "NOT_CHECKED"

    def _valid(s: SnapshotResult | None) -> bool:
        if s is None:
            return False
        if s.exit_code_roles != 0 or s.exit_code_mems != 0:
            return False
        if not s.roles_output.strip():
            return False
        return bool(re.fullmatch(r"\d+", s.mems_output.strip()))

    if not _valid(before) or not _valid(after):
        return "FAILED"
    assert after is not None
    b_val = f"{before.roles_output.strip()} | mems={before.mems_output.strip()}"
    a_val = f"{after.roles_output.strip()} | mems={after.mems_output.strip()}"
    return "UNCHANGED" if b_val == a_val else "FAILED"


def evaluate_cleanup(
    *,
    lifecycle_state: str,
    stop_exit_code: int | None,
    remaining_pids: list[int],
    delete_succeeded: bool,
) -> dict[str, bool | str]:
    stopped = False
    deleted = False
    manifest_deleted = False
    final_state = lifecycle_state

    if lifecycle_state in {"START_REQUESTED", "STARTED"}:
        final_state = "STOP_REQUESTED"
        stopped = (stop_exit_code == 0) and (len(remaining_pids) == 0)
        if stopped:
            final_state = "STOPPED"
    elif lifecycle_state == "INITIALIZED":
        stopped = True

    if stopped and delete_succeeded:
        deleted = True
        final_state = "DELETED"

    if stopped and deleted:
        manifest_deleted = True

    return {
        "final_state": final_state,
        "stopped": stopped,
        "deleted": deleted,
        "manifest_deleted": manifest_deleted,
    }


def test_startup_timeout_triggers_stop_and_retains_manifest_if_stop_fails() -> None:
    res = evaluate_cleanup(
        lifecycle_state="START_REQUESTED",
        stop_exit_code=1,
        remaining_pids=[4242],
        delete_succeeded=False,
    )
    assert res["stopped"] is False
    assert res["deleted"] is False
    assert res["manifest_deleted"] is False


def test_stop_zero_but_process_alive_fails_and_retains_manifest() -> None:
    res = evaluate_cleanup(
        lifecycle_state="STARTED",
        stop_exit_code=0,
        remaining_pids=[9999],
        delete_succeeded=False,
    )
    assert res["stopped"] is False
    assert res["deleted"] is False
    assert res["manifest_deleted"] is False


def test_delete_failure_retains_manifest() -> None:
    res = evaluate_cleanup(
        lifecycle_state="STARTED",
        stop_exit_code=0,
        remaining_pids=[],
        delete_succeeded=False,
    )
    assert res["stopped"] is True
    assert res["deleted"] is False
    assert res["manifest_deleted"] is False


def test_manifest_deleted_only_after_stop_and_delete_succeed() -> None:
    res = evaluate_cleanup(
        lifecycle_state="STARTED",
        stop_exit_code=0,
        remaining_pids=[],
        delete_succeeded=True,
    )
    assert res == {
        "final_state": "DELETED",
        "stopped": True,
        "deleted": True,
        "manifest_deleted": True,
    }


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (None, None, "NOT_CHECKED"),
        (
            SnapshotResult(1, "", 0, "0"),
            SnapshotResult(0, "erp_app|t|f|f", 0, "0"),
            "FAILED",
        ),
        (
            SnapshotResult(0, "erp_app|t|f|f", 0, "0"),
            SnapshotResult(0, "", 0, "0"),
            "FAILED",
        ),
        (
            SnapshotResult(0, "", 0, "0"),
            SnapshotResult(0, "", 0, "0"),
            "FAILED",
        ),
        (
            SnapshotResult(0, "erp_app|t|f|f", 0, "not-an-int"),
            SnapshotResult(0, "erp_app|t|f|f", 0, "not-an-int"),
            "FAILED",
        ),
        (
            SnapshotResult(0, "erp_app|t|f|f", 0, "0"),
            SnapshotResult(0, "erp_app|t|f|f", 0, "1"),
            "FAILED",
        ),
        (
            SnapshotResult(0, "erp_app|t|f|f", 0, "0"),
            SnapshotResult(0, "erp_app|t|f|f", 0, "0"),
            "UNCHANGED",
        ),
    ],
)
def test_shared_snapshot_comparison_matrix(
    before: SnapshotResult | None,
    after: SnapshotResult | None,
    expected: str,
) -> None:
    assert evaluate_snapshot_comparison(before, after) == expected
