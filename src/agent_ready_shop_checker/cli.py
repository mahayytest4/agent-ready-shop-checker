"""Command-line interface: agent-ready-shop-checker [URL ...] [--json]."""

from __future__ import annotations

import argparse
import json
import sys

from .checker import __version__, audit_html, audit_url, render_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-ready-shop-checker",
        description=(
            "Audit a shop/menu page for machine-readable facts an AI agent "
            "needs: Schema.org business data, WhatsApp/tel/maps links, "
            "visible prices, llms.txt/robots/sitemap, and RTL/mobile basics. "
            "A fetch failure is reported as inconclusive, never scored."
        ),
    )
    parser.add_argument("urls", nargs="*", help="shop/menu URL(s) to audit")
    parser.add_argument(
        "--file", metavar="PATH",
        help="audit a local HTML file instead of fetching (site-level "
             "checks are skipped)",
    )
    parser.add_argument(
        "--file-url", default="https://example.com/",
        help="URL the local file is treated as living at "
             "(default: https://example.com/)",
    )
    parser.add_argument("--json", action="store_true",
                        help="emit JSON instead of the human-readable report")
    parser.add_argument("--no-site-files", action="store_true",
                        help="skip /llms.txt, /robots.txt, /sitemap.xml checks")
    parser.add_argument("--timeout", type=float, default=15.0,
                        help="fetch timeout in seconds (default: 15)")
    parser.add_argument(
        "--min-score", type=int, default=None, metavar="N",
        help="exit 1 if any audited score is below N (for CI gates)",
    )
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    reports = []
    if args.file:
        try:
            with open(args.file, encoding="utf-8", errors="replace") as fh:
                html = fh.read()
        except OSError as exc:
            print(f"error: cannot read {args.file}: {exc}", file=sys.stderr)
            return 2
        reports.append(audit_html(html, args.file_url,
                                  final_url=args.file_url, site_files=None))
    for url in args.urls:
        reports.append(audit_url(url, timeout=args.timeout,
                                 check_site_files=not args.no_site_files))
    if not reports:
        build_parser().print_usage(sys.stderr)
        print("error: give at least one URL or --file PATH", file=sys.stderr)
        return 2

    if args.json:
        payload = [r.to_dict() for r in reports]
        print(json.dumps(payload if len(payload) > 1 else payload[0],
                         ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(render_text(r) for r in reports))

    if any(r.score is None for r in reports):
        return 2  # inconclusive: the audit itself could not run
    if args.min_score is not None and any(
        r.score < args.min_score for r in reports
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
