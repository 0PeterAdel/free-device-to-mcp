# Contributing

Everyone is welcome, including first-time contributors and non-code contributors. We particularly need Windows/macOS compatibility reports, accessibility checks, documentation and installer feedback.

## Workflow
1. Find or open an issue; agree on scope before changing code. Request access while the project is private.
2. Fork or create a short-lived branch from main: feat/, fix/, docs/, test/, chore/.
3. Keep changes focused. Use Conventional Commits, e.g. feat(auth): add token expiry, fix(ui): deduplicate activity, docs(windows): explain installation.
4. Run relevant checks and add regression tests. Update English documentation; report actual test evidence, limitations and any AI-assisted work.
5. Open a PR targeting main with a conventional title, linked issue, test results and risks.
6. Request independent maintainer review; address discussions. Squash merge only after required checks and review.

No direct pushes to main, self-approval, force pushes, secrets or fabricated test results. GitHub Issues is the tracker. A solo-maintainer exception requires an explicit documented decision, not fabricated approval.

## Development and testing
Python 3.11+ is the planned minimum. Use a dedicated regular user and synthetic fixtures. Run `python -m unittest discover -s tests -v` from the repository root. Smoke tests use loopback only, synthetic data and fixed diagnostics. Never expose the dashboard or an unauthenticated shell. Stop the temporary tunnel after testing.

## Platform reports
Include OS/version, architecture, Python version, AI client and plan, steps, expected and actual behavior, sanitized evidence. State what was not tested. Security reports go through SECURITY.md.

## Definition of done
Issue scope met; tests and evidence; docs; no secrets; relevant security review; CI passes; discussions resolved; independent maintainer approval.
