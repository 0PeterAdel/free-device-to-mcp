# Contributing

FreeMCP welcomes contributions to its runtime, desktop integration, documentation and platform compatibility. Review the [roadmap](ROADMAP.md), [open issues](https://github.com/0PeterAdel/free-device-to-mcp/issues) and [open pull requests](https://github.com/0PeterAdel/free-device-to-mcp/pulls) before starting.

## Contribution workflow

1. Agree on the scope of an existing issue or propose a distinct improvement. Check for duplicate work.
2. Fork the repository, create a branch from `main` (feat/, fix/, docs/, test/, chore/) and make a focused change. Documentation can also be edited through GitHub's web editor.
3. Use Conventional Commits and include relevant tests or evidence. Update affected documentation and disclose any AI-assisted work.
4. Open a pull request against `main` with the problem, solution, related issue where applicable, validation and risks.
5. Address review feedback. Squash merge only after required checks and independent maintainer review.

No direct pushes to main, self-approval, force pushes, secrets or fabricated test results. A solo-maintainer exception requires an explicit documented decision, not fabricated approval.

## Development and testing

Python 3.11+ is the planned minimum. From the repository root, run:

```sh
python -m unittest discover -s tests -v
```

Use a dedicated regular user and synthetic fixtures. Smoke tests use loopback only; documentation and offline tests do not require a paid AI plan or public tunnel. Never expose the dashboard or an unauthenticated shell. Stop temporary tunnels after testing.

For documentation changes, check rendered Markdown, links and factual claims against the implementation or verified observations. State what was and was not tested.

## Platform compatibility and accessibility

Reports should include OS/version, architecture, Python version, relevant AI client/plan (if applicable), reproduction steps, expected and actual behavior, and sanitized evidence. See [validation](docs/validation.md), [installation](docs/installation.md) and [desktop integration](docs/desktop-discovery.md). Keep changes specific to the observed problem.

## Security

Read [SECURITY.md](SECURITY.md) before working on authorization, permissions, command execution, file sharing or private persistence. Report vulnerabilities privately; never publish credentials, private URLs or personal data. Do not bypass OAuth or operating-system consent.

## Definition of done

Agreed scope met; relevant tests and evidence; updated docs when applicable; no secrets; relevant security review; CI passes; discussions resolved; independent maintainer approval.
