# Agent-Ready Shop Checker

**Can an AI agent actually read your shop?**

When a customer asks an AI assistant "is this cafe open now, what does a
cappuccino cost, and how do I order?", the assistant can only answer from
facts it can verify on the page. Many small-shop and menu pages look fine to
humans but expose almost nothing machine-readable: no structured business
data, no opening hours an agent can parse, prices baked into photos, no
tap-to-call or WhatsApp link in the HTML.

`agent-ready-shop-checker` audits a shop/menu URL for exactly those facts and
reports a score out of 100, the checks that passed and failed, and a concrete
fix for every failure. It is a single Python package, standard library only,
no dependencies, no API keys, no tracking.

> Honest limit up front: the score measures **machine-readable facts only**.
> It does not promise sales, search ranking, or AI recommendations, and a
> high score does not mean any particular assistant will recommend the shop.

## What it checks

- **Reachable over HTTPS** (200 response)
- **Schema.org JSON-LD**: business type (`Restaurant`, `CafeOrCoffeeShop`,
  `Store`, `LocalBusiness`, ...), `openingHours`, `telephone`, `address`,
  `hasMenu`, `sameAs` profile links
- **Contact/order actions in the HTML**: WhatsApp (`wa.me`) link, `tel:`
  tap-to-call link, maps/directions link
- **Prices as visible text** with a currency (JOD, دينار, شيكل, EGP, $, €, ...)
  — not only inside images
- **Site-level agent files**: `/llms.txt`, `/robots.txt`, `/sitemap.xml`
  (presence *and* basic content sanity)
- **Page basics**: title, meta description, mobile viewport, declared
  `lang`, `dir="rtl"` on right-to-left language pages, image `alt` coverage

If the page cannot be fetched, the result is **inconclusive** — the tool
never invents a score for a page it could not read.

## Install

```bash
git clone https://github.com/mahayytest4/agent-ready-shop-checker.git
cd agent-ready-shop-checker
pip install -e .
```

Requires Python 3.9+. No runtime dependencies.

## Usage

```bash
# Audit a live shop/menu page
agent-ready-shop-checker https://example.com/menu

# Machine-readable output (for scripts and CI)
agent-ready-shop-checker https://example.com/menu --json

# Audit several pages at once
agent-ready-shop-checker https://example.com/ https://example.com/menu

# Audit a local HTML file before publishing it
agent-ready-shop-checker --file page.html

# Skip the site-level file checks
agent-ready-shop-checker https://example.com/menu --no-site-files

# CI gate: fail if the score drops below a threshold
agent-ready-shop-checker https://example.com/menu --min-score 70
```

Exit codes: `0` audited (and above `--min-score` if given), `1` below
`--min-score`, `2` inconclusive (fetch failed) or usage error.

Without installing, from a clone:

```bash
PYTHONPATH=src python3 -m agent_ready_shop_checker https://example.com/menu
```

## Example report

Auditing the bundled complete fixture (`tests/fixtures/complete.html`, a
fictional Arabic cafe page with full structured data):

```text
$ agent-ready-shop-checker --file tests/fixtures/complete.html
Agent-Ready Shop Checker — https://example.com/
Score: 100/100 (23/23 weighted checks)

Passed:
  [ok]   reachable_https — status=200 final=https://example.com/
  [ok]   title — مقهى تجريبي — المنيو والطلب
  [ok]   schema_business — types=['CafeOrCoffeeShop', 'PostalAddress']
  [ok]   opening_hours — present
  [ok]   whatsapp_link — 1 WhatsApp link(s)
  ...
```

And a minimal page with nothing machine-readable scores low, with a fix for
every failure:

```text
$ agent-ready-shop-checker --file tests/fixtures/minimal.html
Score: 9/100 (2/22 weighted checks)

Failed — concrete fixes:
  [fail] schema_business — types=none (no valid JSON-LD)
         fix: Add Schema.org JSON-LD for the business (Restaurant,
         CafeOrCoffeeShop, Store, LocalBusiness...) with name and url.
  [fail] whatsapp_link — 0 WhatsApp link(s)
         fix: Add a https://wa.me/<number> order/contact link.
  ...
```

Full generated samples live in [`examples/`](examples/).

## Use it as a library

```python
from agent_ready_shop_checker import audit_url, audit_html

report = audit_url("https://example.com/menu")
print(report.score, report.verdict)
for check in report.checks:
    if not check.ok:
        print(check.id, "->", check.fix)
```

## Why this exists

This tool grew out of real client work setting up small shops and QR menus
in Jordan: an internal "agent-readiness" quality checklist applied before
handing a shop its pages. Turning the checklist into a runnable checker made
before/after audits repeatable and auditable instead of a manual opinion.
It is published so other freelancers and small agencies can run the same
check on their own clients' pages.

## Roadmap

- [ ] Microdata / RDFa structured data (JSON-LD only today)
- [ ] `openingHoursSpecification` detail checks (per-day hours, special days)
- [ ] Menu-item level checks (Menu/MenuItem schema, price currency in schema)
- [ ] Optional HTML report output
- [ ] More currencies and price formats from real-world pages (issues welcome)

## Limits

- One page per audit; it does not crawl the whole site.
- No JavaScript rendering: facts injected only by client-side JS are
  invisible to the checker (which is itself a useful signal — many agents
  see the same thing).
- Price detection is a text pattern, not a full menu parser.
- The weighting is a judgment call, documented in `checker.py`; open an
  issue if you think a check is weighted wrong.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Tests are fixture-based and need no
network: `python -m unittest discover -s tests -v`.

## License

[MIT](LICENSE)
