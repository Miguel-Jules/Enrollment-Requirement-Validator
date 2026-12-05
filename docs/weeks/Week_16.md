# Week 16: Performance and recovery

Course schedule: November 16-20; deadline November 20, 2026 (PHT).

Version: `v0.16.0`. Prepared on December 5, 2026 with actual Git timestamps. This milestone maps current work to the guide; it does not prove a past submission.

## Work and design

Recorded bounded workload results and the SQLite backup/recovery procedure.

Ordinary workload: 2 concurrent clients, 40 authenticated reads. Peak simulation: 10 clients, 160 reads. These short localhost runs do not measure production capacity. CPU/RSS are unavailable in the original Windows measurement helper (blank CSV fields), not zero. Read the measured duration, p95 and errors in the CSV. Health: GET /api/health. Back up SQLite with its backup API, stop the server, restore to a separate DB path, run health and workflow checks, then select that path at restart. Keep the previous DB/build for rollback.

## Evidence

See [measured evidence](../../evidence/2026-12-05-rerun/Week_16/W16_P23_Workload_Measurements.csv) and the [evidence index](../Evidence_Index.md).

## Individual contribution

Assistant-assisted implementation and verification are acknowledged. The student must record their own reviewed changes, test reruns, reflection and defense preparation; these are not fabricated here.
