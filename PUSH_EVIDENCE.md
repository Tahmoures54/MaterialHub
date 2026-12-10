# Push and Verification Evidence

**Status: NOT VERIFIED — DO NOT MERGE**

| Gate | Evidence | Status |
|---|---|---|
| Baseline main CI | Main run 48332805416: 3 jobs succeeded; 146 passed, 1 skipped; 89.08% coverage | Baseline only |
| Audit branch CI | No branch-specific run verified | BLOCKED |
| Ruff | Not run on audit branch | BLOCKED |
| Mypy | Not run on audit branch | BLOCKED |
| Full pytest | Not run on audit branch | BLOCKED |
| Bandit | Not run on audit branch | BLOCKED |
| pip-audit | Not run on audit branch | BLOCKED |
| PostgreSQL migration/upgrade | Main CI has integration checks; not run on audit branch | BLOCKED |
| Migration drift | No explicit CI gate confirmed | OPEN |
| Tenant isolation | Existing tests found; full required matrix not run here | NOT VERIFIED |
| Seven-stage lifecycle | Downstream E2E exists; full seven-stage proof not run | NOT VERIFIED |
| Pre-purchase QC | Tender path checks; direct PO route gap found | FAIL |
| Receiving QC | Existing workflow/test scaffolding found; branch verification absent | NOT VERIFIED |
| Backup/restore | Main CI has isolated PostgreSQL round trip; branch verification absent | NOT VERIFIED |
| Push/PR | Audit branch has no remediation code commits or PR | NOT COMPLETE |

## Local execution record
No local test/lint/migration command was run because checkout failed with DNS resolution error (see BLOCKER.md). No fabricated exit codes are recorded.

## Release decision
Do not merge, deploy or claim completion until every required gate is rerun against the final audit branch and this table is updated with exact command, exit code and CI run/commit references.
