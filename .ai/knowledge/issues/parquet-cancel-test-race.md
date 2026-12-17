---
id: parquet-cancel-test-race
kind: issue
status: INFERRED
found: "2026-12-05"
related: [DRIVN-63, DRIVN-68]
evidence:
  - tests/integration/test_parquet_profile.py
  - apps/local-api/local_api/profile_jobs.py
---

# The Parquet full-profile cancel test can lose its race on a fast runner

**Symptom.** In PR #63's run 47516637920, attempt 1 (`9312353`, DRIVN-68, macOS),
`test_parquet_profile.py::test_cancelling_a_full_profile_stops_its_read_and_it_ends_cancelled` failed with 1 failed,
2942 passed: `raised` was `[]`, not `[duckdb.InterruptException]`. Its earlier asserts passed: the cancel was
accepted, the run ended `cancelled` within the limit, with no metrics and no failure. The rerun of the macOS job alone
(attempt 2) passed, as did macOS in the PR's two earlier runs. DRIVN-68 changed neither the Parquet read nor this test.

**Cause (INFERRED).** The test cancels once `load_parquet_rows` has started reading every row of a 5,000,000-row
file, and expects that read to be interrupted. On a fast runner the read can finish before the cancel request
arrives; the run is then stopped at its next check instead, so it still ends `cancelled`, but the read raised nothing.
Not reproduced locally.

**Seen.** Only this once among the 40 latest failed CI runs (checked 2026-12-05).

**Fix (not done).** Make the read outlast the cancel for certain, for example a file large enough that no runner reads
it in the time a cancel takes, or a read held open by the test until the cancel has been sent. Worth a ticket if it
happens again.
