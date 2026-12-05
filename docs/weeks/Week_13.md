# Week 13: Automation foundation

Course schedule: October 26-30; deadline October 30, 2026 (PHT).

Version: `v0.13.0`. Prepared on December 5, 2026 with actual Git timestamps. This milestone maps current work to the guide; it does not prove a past submission.

## Work and design

Imported the supplied Flutter/Python/SQLite prototype and documented the bounded workflow. This initial snapshot includes existing security and UI code; it is not a reconstruction of historical weekly source.

Submit -> detect missing references -> schedule reminder and escalation -> correct -> reviewer verifies -> Complete. SQLite transactions and a unique (case_id, kind) key prevent duplicate jobs. Polling runs every second; transient failures retry after 3 seconds, at most 3 attempts; permanent failures require reviewer follow-up.

## Evidence

See [measured evidence](../../evidence/2026-12-05-rerun/Week_13/W13_P23_Automation_Results.csv) and the [evidence index](../Evidence_Index.md).

## Individual contribution

Assistant-assisted implementation and verification are acknowledged. The student must record their own reviewed changes, test reruns, reflection and defense preparation; these are not fabricated here.
