# Contributing to LocalCite

Thanks for helping improve LocalCite. 中文和英文贡献均欢迎，优先提交边界明确、可复现的小改动。

## Scope and workflow

- This repository covers local reference import, deduplication, citation formatting and GTK4 UI. Search existing issues and PRs first; for substantial design changes, describe the intended behavior and trade-offs before writing a large patch.
- Fork or create a focused branch from the default branch. Keep one independent change per PR; explain the motivation, compatibility and failure cases.
- Read the README and the repository's existing development and CI guidance. Keep generated builds, local configuration, secrets and unrelated changes out of the patch.
- Add regression coverage where behavior changes. Reviewers need concrete evidence, not a claim that an AI agent or a test has validated everything. Human and AI-assisted contributions follow the same evidence standard.

## Build and test

Python 3.11 or later. GTK4/PyGObject, Xvfb and Xauth are needed for the display smoke test.

`python3 -m unittest discover -s tests -v`

`xvfb-run -a python3 tests/gui_smoke.py`

State the citation format, import/export type, OS/Python version and a tiny synthetic record. Verify DOI/title matching and transaction rollback. Use invented bibliographic records; never include personal libraries or research database credentials.

If a check requires hardware, a GUI, a network service or other unavailable prerequisites, report what was run and what remains unverified. Never fabricate results.

## Reports and pull requests

Use the issue and PR templates to provide a minimal reproduction, expected behavior, actual evidence and checks. Treat other contributors respectfully. Report security-sensitive vulnerabilities privately through the repository's GitHub private vulnerability reporting if enabled, or contact a maintainer privately before disclosure. Avoid posting private files, credentials or sensitive logs.

Contributions must be yours to submit and compatible with the existing MIT repository license. Preserve copyright and license notices. Maintainers retain review and release decisions.
