# Manifest Binding Report — Iteration 001D-A8

## Helper & Enforcement (`backend/tests/test_pg_roles_bootstrap.py`)
```python
def _assert_manifest_matches_live_dir(manifest_data_dir: str, live_data_dir: str) -> None:
    manifest_data_path = Path(manifest_data_dir).resolve(strict=False)
    live_data_path = Path(live_data_dir).resolve(strict=False)
    if manifest_data_path != live_data_path:
        raise RuntimeError(...)
```
Called directly inside `_assert_disposable_cluster()` before every cluster-wide mutation path.

## Regression Test Coverage
- `test_manifest_rejects_different_directory_inside_same_approved_root`:
  - Identical canonical paths (`approved-root/cluster-A == approved-root/cluster-A`) → **PASS**.
  - Distinct directories inside the same approved root (`approved-root/cluster-A != approved-root/cluster-B`) → raises `RuntimeError` (**PASS**).
- `test_manifest_validation_rejects_missing_and_mismatched`: missing manifest, bad port (`5432`), path outside root → all raise `RuntimeError`.
- `test_disposable_cluster_guard_anchored_matrix`: wrong DB, wrong port, wrong data dir, remote host, shared data dir, missing/mismatched UUID marker, non-PG18 version → all raise `RuntimeError`.
- `test_caller_cannot_override_anchored_root_via_env`: setting `ERP_PG_DISPOSABLE_TEST_ROOT` cannot override anchored root.
