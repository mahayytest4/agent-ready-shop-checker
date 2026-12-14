"""Fixture-based tests. No network: fetchers are injected fakes."""

import json
import os
import sys
import unittest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "src")
)

from agent_ready_shop_checker import audit_html, audit_url, render_text  # noqa: E402
from agent_ready_shop_checker.cli import main  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return fh.read()


def check_map(report):
    return {c.id: c for c in report.checks}


GOOD_SITE_FILES = {
    "/llms.txt": (200, "# Example Cafe\nHours Mo-Su 08:00-23:00. Menu: /menu\n"),
    "/robots.txt": (200, "User-agent: *\nAllow: /\n"),
    "/sitemap.xml": (200, '<?xml version="1.0"?><urlset></urlset>'),
}


class CompleteFixtureTest(unittest.TestCase):
    def setUp(self):
        self.report = audit_html(
            load("complete.html"), "https://example.com/",
            site_files=GOOD_SITE_FILES,
        )
        self.checks = check_map(self.report)

    def test_scores_100(self):
        self.assertEqual(self.report.score, 100)
        self.assertEqual(self.report.verdict, "audited")

    def test_schema_and_contact_checks_pass(self):
        for cid in ("schema_business", "opening_hours", "telephone_in_schema",
                    "address_in_schema", "menu_in_schema", "sameAs_profiles",
                    "whatsapp_link", "tel_link", "maps_link",
                    "prices_visible_text", "rtl_direction", "llms_txt"):
            self.assertTrue(self.checks[cid].ok, cid)


class MinimalFixtureTest(unittest.TestCase):
    def setUp(self):
        self.report = audit_html(
            load("minimal.html"), "http://example.com/",
            site_files={"/llms.txt": (404, ""), "/robots.txt": (404, ""),
                        "/sitemap.xml": (404, "")},
        )
        self.checks = check_map(self.report)

    def test_scores_low_and_every_failure_has_a_fix(self):
        self.assertLess(self.report.score, 30)
        for check in self.report.checks:
            if not check.ok:
                self.assertTrue(check.fix, f"{check.id} has no fix text")

    def test_key_failures(self):
        for cid in ("reachable_https", "schema_business", "whatsapp_link",
                    "meta_description", "viewport_mobile", "lang_declared",
                    "image_alt_coverage", "llms_txt"):
            self.assertFalse(self.checks[cid].ok, cid)


class RobustnessTest(unittest.TestCase):
    def test_fetch_failure_is_inconclusive_never_scored(self):
        def dead_fetcher(url, timeout):
            return None, url, "ERROR: connection refused"

        report = audit_url("https://example.com/", fetcher=dead_fetcher)
        self.assertIsNone(report.score)
        self.assertEqual(report.verdict, "inconclusive_fetch_failed")
        self.assertIn("INCONCLUSIVE", render_text(report))

    def test_malformed_jsonld_does_not_crash(self):
        html = ('<html lang="en"><head><title>Broken schema shop</title>'
                '<script type="application/ld+json">{not json</script>'
                "</head><body>hi</body></html>")
        report = audit_html(html, "https://example.com/")
        self.assertFalse(check_map(report)["schema_business"].ok)

    def test_rtl_language_without_dir_fails_direction_check(self):
        html = ('<html lang="ar"><head><title>محل تجريبي للفحص</title>'
                "</head><body>مرحبا</body></html>")
        checks = check_map(audit_html(html, "https://example.com/"))
        self.assertTrue(checks["lang_declared"].ok)
        self.assertFalse(checks["rtl_direction"].ok)

    def test_price_formats(self):
        for snippet in ("قهوة 2.50 دينار", "Coffee $3", "شاي 10 شيكل",
                        "وجبة 45 EGP", "3.00 JOD"):
            html = (f'<html lang="en"><head><title>Price test shop</title>'
                    f"</head><body>{snippet}</body></html>")
            checks = check_map(audit_html(html, "https://example.com/"))
            self.assertTrue(checks["prices_visible_text"].ok, snippet)

    def test_llms_txt_spa_fallback_html_fails(self):
        # Found in real audits 2026-12-14: SPA hosts serve index.html with
        # status 200 for /llms.txt; that is not an llms.txt.
        site_files = dict(GOOD_SITE_FILES)
        site_files["/llms.txt"] = (
            200, '<!DOCTYPE html>\n<html lang="ar"><head><title>Menu</title>'
                 "</head><body>app</body></html>")
        report = audit_html(load("complete.html"), "https://example.com/",
                            site_files=site_files)
        self.assertFalse(check_map(report)["llms_txt"].ok)

    def test_site_files_skipped_when_none(self):
        report = audit_html(load("complete.html"), "https://example.com/",
                            site_files=None)
        self.assertNotIn("llms_txt", check_map(report))

    def test_report_is_json_serialisable(self):
        report = audit_html(load("complete.html"), "https://example.com/",
                            site_files=GOOD_SITE_FILES)
        payload = json.loads(json.dumps(report.to_dict(), ensure_ascii=False))
        self.assertEqual(payload["score"], 100)
        self.assertTrue(all("fix" in c for c in payload["checks"]))


class CliTest(unittest.TestCase):
    def test_cli_file_json_exit_zero(self):
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--file", os.path.join(FIXTURES, "complete.html"),
                         "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["score"], 100)

    def test_cli_min_score_gate(self):
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()):
            code = main(["--file", os.path.join(FIXTURES, "minimal.html"),
                         "--min-score", "50"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
