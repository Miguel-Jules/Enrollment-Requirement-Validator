# Weekly versions and releases

All six milestones are created now with real timestamps. The guide dates have passed; no future weekly schedule or backdated commits are configured.

Repository name: `enrollment-requirement-validator` under `Miguel-Jules`. The remote URL must be supplied/confirmed before pushing.

- Week 13: `v0.13.0` ? Automation foundation
- Week 14: `v0.14.0` ? Secure integration
- Week 15: `v0.15.0` ? Testing and hardening
- Week 16: `v0.16.0` ? Performance and recovery
- Week 17: `v0.17.0` ? UAT and documentation
- Week 18: `v1.0.0` ? Final demonstration and release

Each annotated Git tag identifies a local snapshot. A tag is not a published GitHub Release. After authenticated write access is available, push main and the six tags, then publish releases using the corresponding `docs/weeks/Week_N.md` as notes. Package the final compiled app, backend, source and evidence without local databases, credentials or private keys.

Human tasks: verify repository access, complete genuine contribution/reflection notes, obtain any required course approval and submit via the official platform.

## Publishing after repository access is ready

Install GitHub CLI and authenticate using `gh auth login` (never paste credentials into chat). From the project root, run `py -3 tools/package_release.py`, then `powershell -File tools/publish_releases.ps1 -Repository Miguel-Jules/enrollment-requirement-validator` using the actual repository name. The script pushes without force, creates the six releases from the weekly notes, preserves existing releases, and uploads the final runnable ZIP. It does not schedule future work. The publishing script is syntax-checked locally; remote operations remain untested until access is available.
