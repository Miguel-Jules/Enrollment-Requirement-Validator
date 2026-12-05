# Week 14: Secure integration

Course schedule: November 2-6; deadline November 6, 2026 (PHT).

Version: `v0.14.0`. Prepared on December 5, 2026 with actual Git timestamps. This milestone maps current work to the guide; it does not prove a past submission.

## Work and design

Recorded the security design and verified protected API exchanges.

Passwords use salted PBKDF2-SHA256 (300,000 iterations); SQLite holds session-token digests. The server checks ownership and reviewer permissions on each operation. HTTPS is supported with a locally trusted certificate. Secrets and the existing database are excluded from Git. HTTP is loopback-only for the classroom demo. No login throttling or production identity integration is implemented.

## Evidence

See [measured evidence](../../evidence/2026-12-05-rerun/Week_14/W14_P23_Secure_Exchange_Results.csv) and the [evidence index](../Evidence_Index.md).

## Individual contribution

Assistant-assisted implementation and verification are acknowledged. The student must record their own reviewed changes, test reruns, reflection and defense preparation; these are not fabricated here.
