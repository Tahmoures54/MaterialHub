# Local Checkout Limitation — MaterialHub Audit

**Date:** 2026-12-10

## Observed limitation

The local container could not clone the repository:

```text
fatal: unable to access 'https://github.com/Tahmoures54/MaterialHub.git/':
Could not resolve host: github.com
Exit code: 128
```

## Impact and mitigation

- Local interactive debugging and manual shell execution were unavailable.
- GitHub API source reads/writes remained available.
- This did not block verification: GitHub Actions run [#826](https://github.com/Tahmoures54/MaterialHub/actions/runs/48520024546) checked out the exact branch commit and passed Ruff, Mypy, 147 pytest cases (1 skipped), Bandit, pip-audit, PostgreSQL migration/upgrade/backup checks, smoke tests, Docker build and Trivy.
- Do not claim local test commands were run. Use the branch CI run as the recorded verification evidence.

## Remaining operator-only verification

The live Production database revision, production secrets/configuration and real customer data were not inspected. Verify the deployed DB revision against repository migration head `20261210_0025` before production release. Never upload production secrets or customer data to unblock local debugging.
