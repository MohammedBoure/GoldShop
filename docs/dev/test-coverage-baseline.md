# Test Coverage Baseline

This project uses `coverage.py` with `unittest`.

Install the developer test dependency:

```powershell
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the default critical coverage baseline:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_coverage.ps1
```

The default scope is `Critical`. It covers the versement, sales, POS, document, permissions, logging, and settings tests that protect the highest-risk workflows. Its report is limited to the matching production files, so the total is a useful critical-path baseline rather than a project-wide percentage.

Run the broad non-live suite when you need a wider report:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_coverage.ps1 -Scope AllNonLive
```

The critical and broad non-live scopes exclude `test\data_layer\test_live_*` because those tests are slow and depend on live integration state.

Optional commands:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_coverage.ps1 -Html
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_coverage.ps1 -FailUnder 65
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_coverage.ps1 -Scope Live
```

The coverage settings live in `.coveragerc`. Generated coverage data and HTML reports should not be committed.
