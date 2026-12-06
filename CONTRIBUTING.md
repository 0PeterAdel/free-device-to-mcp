# Contributing

Everyone is welcome, including first-time contributors and non-code contributors. We particularly need Windows/macOS compatibility reports, accessibility checks, documentation and installer feedback.

## Make your first contribution

You do not need to understand the entire codebase, have a paid AI subscription, or expose your computer to the internet to contribute. Start with a focused documentation improvement, a reproducible test, or a real platform compatibility finding.

1. Browse [open issues](https://github.com/0PeterAdel/free-device-to-mcp/issues) and check [open pull requests](https://github.com/0PeterAdel/free-device-to-mcp/pulls) to avoid duplicate work.
2. Choose a small task from the suggestions below. Coordinate the scope with a maintainer before starting; use an existing issue when it applies.
3. Fork the repository and make your own change. For a documentation-only fix, GitHub's web editor can create a fork, branch and pull request without installing anything.
4. Explain the problem, your change and how you checked it. Submit a pull request against `main` and address review feedback.

### Small, useful places to start

| Area | Where to look | What a useful contribution demonstrates |
| --- | --- | --- |
| Documentation consistency | [AI connection guide](docs/clients.md) and [Installation](docs/installation.md), reconnect sections | Identify and correct a verified mismatch with current behavior. See [#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59). |
| Windows instructions | [Windows portable setup](docs/installation.md#windows) | Reproduce a missing or misleading step on a real Windows device and document the correction. |
| macOS instructions | [macOS portable setup](docs/installation.md#macos) | Reproduce a missing or misleading step on a real macOS device and document the correction. |
| Accessibility | [Desktop UI tracking issue #3](https://github.com/0PeterAdel/free-device-to-mcp/issues/3) | Identify one reproducible keyboard navigation, focus, contrast or accessible-label issue. Keep any fix narrowly scoped. |
| Regression tests | [tests/](tests/) | Add a missing focused test for existing behavior using synthetic fixtures; explain what regression it catches. |
| Provider compatibility | [#41](https://github.com/0PeterAdel/free-device-to-mcp/issues/41) and [validation evidence](docs/validation.md) | Document one actual supported or unsupported capability, with sanitized evidence and limitations. |
| Documentation accessibility | [README](README.md) and [docs/](docs/) | Improve a demonstrably unclear instruction, meaningful image description or broken documentation link. |

These are investigation starting points, not a claim that every area contains an unfixed bug. Check current behavior and existing work first. A small contribution is welcome when it delivers a real improvement; cosmetic churn, duplicate submissions and fabricated results are not useful. Each contributor should independently verify and submit their own work.

### Keep the first change safe and focused

- Prefer a documentation-only change or an isolated regression test.
- Do not modify authorization, permission persistence, remote execution, updater trust, storage boundaries, or installer behavior as an incidental first contribution.
- Use synthetic data and a regular, non-administrator test account. Do not share ngrok tokens, pairing codes, private URLs or personal file contents.
- No live-provider connection, tunnel, screenshot permission or Full Access is needed for documentation-only work. Never bypass operating-system consent or OAuth.

## Workflow

1. Find an existing issue or coordinate scope before changing code. Open a new issue only for a distinct problem that is not already tracked.
2. Fork or create a short-lived branch from main: feat/, fix/, docs/, test/, chore/.
3. Keep changes focused. Use Conventional Commits, e.g. feat(auth): add token expiry, fix(ui): deduplicate activity, docs(windows): explain installation.
4. Run relevant checks and add regression tests where applicable. Update English documentation; report actual test evidence, limitations and any AI-assisted work.
5. Open a PR targeting main with a conventional title, linked issue where applicable, test results and risks.
6. Request independent maintainer review; address discussions. Squash merge only after required checks and review.

No direct pushes to main, self-approval, force pushes, secrets or fabricated test results. GitHub Issues is the tracker. A solo-maintainer exception requires an explicit documented decision, not fabricated approval.

## Development and testing

Python 3.11+ is the planned minimum. Use a dedicated regular user and synthetic fixtures. Run `python -m unittest discover -s tests -v` from the repository root. Smoke tests use loopback only, synthetic data and fixed diagnostics. Never expose the dashboard or an unauthenticated shell. Stop the temporary tunnel after testing.

For documentation-only pull requests, review rendered Markdown and links, verify any behavioral claims against the source or actual observations, and state that runtime tests were not run if applicable.

## Platform reports

Include OS/version, architecture, Python version, AI client and plan, steps, expected and actual behavior, sanitized evidence. State what was not tested. Security reports go through [SECURITY.md](SECURITY.md).

## Definition of done

Agreed scope met; tests and evidence appropriate to the change; docs; no secrets; relevant security review; CI passes; discussions resolved; independent maintainer approval.
