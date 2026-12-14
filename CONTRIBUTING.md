# Contributing

Thanks for helping small shops become readable by AI agents.

## Ground rules

- **Standard library only.** The zero-dependency property is a feature:
  anyone can run the checker anywhere Python runs.
- **Never invent a score.** If a page cannot be fetched or parsed, the
  result must stay inconclusive or fail that specific check with a clear
  detail — never a guessed number.
- **Every failed check carries a concrete fix.** A check without an
  actionable remedy does not merge.
- **No sales/ranking promises** in code, docs, or output text. The tool
  measures machine-readable facts only.

## Development

```bash
git clone https://github.com/mahayytest4/agent-ready-shop-checker.git
cd agent-ready-shop-checker
pip install -e .
python -m unittest discover -s tests -v
```

Tests are fixture-based and must not depend on the network. New checks need
a fixture (or a snippet in the test) proving both the pass and the fail path.

## Adding a check

1. Add it in `src/agent_ready_shop_checker/checker.py` with a stable `id`,
   a weight, a human-readable `detail`, and a `fix`.
2. Add tests for pass and fail.
3. Mention it in the README "What it checks" list.
4. Note it in `CHANGELOG.md` under Unreleased.

## Reporting a wrong verdict

Open an issue with the URL (or a saved HTML file), the command you ran, the
output you got, and what you expected. Real-world pages that fool the
checker — especially price formats and RTL pages — are the most valuable
reports.
