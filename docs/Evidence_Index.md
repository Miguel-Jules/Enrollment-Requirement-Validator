# Evidence index

The authoritative run is `evidence/2026-12-05-rerun/`. Tests ran on December 5, 2026 using disposable fictional records. The earlier `2026-12-05` folder is a partial run whose Windows cleanup failed; it is not the final run.

- [Week 13: Automation foundation](weeks/Week_13.md) ? `v0.13.0`
- [Week 14: Secure integration](weeks/Week_14.md) ? `v0.14.0`
- [Week 15: Testing and hardening](weeks/Week_15.md) ? `v0.15.0`
- [Week 16: Performance and recovery](weeks/Week_16.md) ? `v0.16.0`
- [Week 17: UAT and documentation](weeks/Week_17.md) ? `v0.17.0`
- [Week 18: Final demonstration and release](weeks/Week_18.md) ? `v1.0.0`

API test IDs: A01?A10 automation; S01?S05 TLS/session protection; I01?I14 integration, validation, ownership and recovery; P01?P03 backup restoration. Browser UI01?UI04 and simulated acceptance U01?U04 have separate CSVs. PNGs capture the actual compiled Flutter workflow. `Run_Environment.json`, `Browser_Environment.json` and `Build_Identity.json` identify the run and build.

The automated checks are not instructor sign-off, stakeholder UAT, historical weekly submissions or evidence of production readiness.

## Final UI build verification

After adding status-specific next-step guidance, browser tests were rerun in `evidence/2026-12-05-final-browser/`. These screenshots and browser result CSVs correspond to the final compiled UI identified in `Build_Identity.json`. The earlier rerun remains the API/automation/performance record and the pre-guidance browser record.
