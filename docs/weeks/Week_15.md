# Week 15: Testing and hardening

Course schedule: November 9-13; deadline November 13, 2026 (PHT).

Version: `v0.15.0`. Prepared on December 5, 2026 with actual Git timestamps. This milestone maps current work to the guide; it does not prove a past submission.

## Work and design

Preserved regression tests for the Windows white screen and fixed SQLite connection cleanup in test tools.

Hardening improvements: explicit JavaScript/WASM MIME types retain nosniff; static files revalidate to avoid stale builds; a visible HTML loading/error state replaces blank startup. The regression test deliberately registers .js as text/plain and verifies correct HTTP headers. Browser checks cover invalid references, correction, completion and recovery.

## Evidence

See [measured evidence](../../evidence/2026-12-05-rerun/Week_15/W15_P23_API_Regression_Results.csv) and the [evidence index](../Evidence_Index.md).

## Individual contribution

Assistant-assisted implementation and verification are acknowledged. The student must record their own reviewed changes, test reruns, reflection and defense preparation; these are not fabricated here.
