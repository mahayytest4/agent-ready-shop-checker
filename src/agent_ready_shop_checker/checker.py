"""Core audit logic for Agent-Ready Shop Checker.

The checker answers one narrow question: does a shop/menu page expose the
facts an AI agent (or any automated client) needs in machine-readable form --
structured business data, contact/order links, visible prices, and the
site-level files agents look for? It does not promise sales, ranking, or
recommendations. A fetch failure is reported as inconclusive, never scored.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Callable, Iterable, Optional

__version__ = "0.1.1"

USER_AGENT = f"AgentReadyShopChecker/{__version__} (+https://github.com/)"
MAX_BYTES = 2_000_000

BUSINESS_TYPES = {
    "LocalBusiness", "Restaurant", "CafeOrCoffeeShop", "Store",
    "Organization", "Menu", "Product", "FoodEstablishment",
    "Bakery", "BarOrPub", "FastFoodRestaurant", "GroceryStore",
    "ConvenienceStore", "ClothingStore", "Pharmacy", "BeautySalon",
    "HairSalon", "HealthAndBeautyBusiness", "ProfessionalService",
}

RTL_LANGS = {"ar", "he", "fa", "ur", "ps", "sd", "yi", "dv", "ckb"}

# A price is a number next to a currency marker, in either order. Covers the
# currencies small shops in the region actually print, plus $/€/£.
_CURRENCY = r"(?:JOD|JD|دينار|د\.?\s?ا\.?|شيكل|₪|EGP|جنيه|SAR|ر\.?\s?س\.?|AED|درهم|\$|€|£)"
_NUMBER = r"\d[\d.,]*"
PRICE_RE = re.compile(
    rf"(?:{_NUMBER}\s*{_CURRENCY}|{_CURRENCY}\s*{_NUMBER})",
    re.IGNORECASE,
)


@dataclass
class Check:
    id: str
    ok: bool
    weight: int
    detail: str
    fix: str = ""  # concrete remedy, shown when the check fails

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Report:
    url: str
    final_url: str
    score: Optional[int]  # None when inconclusive
    verdict: str  # "audited" | "inconclusive_fetch_failed"
    checks: list = field(default_factory=list)
    detail: str = ""

    @property
    def passed_weight(self) -> int:
        return sum(c.weight for c in self.checks if c.ok)

    @property
    def total_weight(self) -> int:
        return sum(c.weight for c in self.checks)

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "final_url": self.final_url,
            "score": self.score,
            "verdict": self.verdict,
            "passed_weight": self.passed_weight,
            "total_weight": self.total_weight,
            "detail": self.detail,
            "checks": [c.to_dict() for c in self.checks],
        }


# A fetcher returns (status, final_url, body_text); status is None on failure.
Fetcher = Callable[[str, float], tuple]


def fetch(url: str, timeout: float = 15.0) -> tuple:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_BYTES).decode("utf-8", "replace")
            return resp.status, resp.geturl(), body
    except urllib.error.HTTPError as exc:
        # A real HTTP answer (404, 403...) is evidence, not a fetch failure.
        try:
            body = exc.read(MAX_BYTES).decode("utf-8", "replace")
        except Exception:
            body = ""
        return exc.code, exc.geturl() or url, body
    except Exception as exc:  # network, TLS, timeout...
        return None, url, f"ERROR: {exc}"


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self.meta: dict = {}
        self.links: list = []
        self.images = 0
        self.images_with_alt = 0
        self.jsonld_blocks: list = []
        self._in_jsonld = False
        self._jsonld_buf = ""
        self.html_attrs: dict = {}
        self.text_parts: list = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.html_attrs = a
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.meta[key.lower()] = a.get("content", "")
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "img":
            self.images += 1
            if (a.get("alt") or "").strip():
                self.images_with_alt += 1
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_jsonld = True
            self._jsonld_buf = ""

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_jsonld:
            self.jsonld_blocks.append(self._jsonld_buf)
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_jsonld:
            self._jsonld_buf += data
        elif data.strip():
            self.text_parts.append(data.strip())


def _walk_schema(obj, types: set, keys: set) -> None:
    if isinstance(obj, dict):
        t = obj.get("@type")
        if t:
            types.update(t if isinstance(t, list) else [t])
        keys.update(obj.keys())
        for value in obj.values():
            _walk_schema(value, types, keys)
    elif isinstance(obj, list):
        for item in obj:
            _walk_schema(item, types, keys)


def parse_schema(blocks: Iterable[str]) -> tuple:
    """Return (types, keys, valid_block_count) from raw JSON-LD blocks."""
    types: set = set()
    keys: set = set()
    valid = 0
    for raw in blocks:
        try:
            _walk_schema(json.loads(raw), types, keys)
            valid += 1
        except (ValueError, TypeError):
            continue  # malformed JSON-LD is ignored, never fatal
    return types, keys, valid


def audit_html(
    html: str,
    url: str,
    final_url: Optional[str] = None,
    status: Optional[int] = 200,
    site_files: Optional[dict] = None,
) -> Report:
    """Audit already-fetched HTML. Pure and network-free (used by tests).

    ``site_files`` maps "/llms.txt" etc. to (status, body); pass None to
    skip the site-level checks entirely (e.g. auditing a local file).
    """
    final_url = final_url or url
    checks: list = []

    def add(cid, ok, weight, detail, fix=""):
        checks.append(Check(cid, bool(ok), weight, detail, "" if ok else fix))

    is_https = final_url.startswith("https://")
    add(
        "reachable_https", status == 200 and is_https, 2,
        f"status={status} final={final_url}",
        "Serve the page over HTTPS with a 200 response; agents distrust "
        "plain-HTTP or erroring pages.",
    )

    page = _PageParser()
    try:
        page.feed(html)
    except Exception as exc:  # HTMLParser is forgiving; belt and braces
        add("parse", False, 1, str(exc), "Fix malformed HTML so parsers can read the page.")

    title = page.title.strip()
    add("title", len(title) >= 5, 1, title[:90] or "missing",
        "Add a descriptive <title> with the shop name and what it sells.")

    desc = page.meta.get("description", "").strip()
    add("meta_description", len(desc) >= 40, 1, desc[:90] or "missing/short",
        "Add a meta description (40+ chars): what the shop is, where, and "
        "how to order.")

    viewport = page.meta.get("viewport", "")
    add("viewport_mobile", "width" in viewport, 1, viewport or "missing",
        'Add <meta name="viewport" content="width=device-width, initial-scale=1">.')

    lang = (page.html_attrs.get("lang") or "").strip().lower()
    direction = (page.html_attrs.get("dir") or "").strip().lower()
    add("lang_declared", bool(lang), 1,
        f"lang={lang or 'missing'} dir={direction or 'missing'}",
        'Declare the page language, e.g. <html lang="ar" dir="rtl">.')
    if lang.split("-")[0] in RTL_LANGS:
        add("rtl_direction", direction == "rtl", 1,
            f"lang={lang} dir={direction or 'missing'}",
            'Right-to-left language pages need dir="rtl" so agents and '
            "browsers order text correctly.")

    types, keys, valid_blocks = parse_schema(page.jsonld_blocks)
    business = sorted(types & BUSINESS_TYPES)
    add("schema_business", bool(business), 3,
        f"types={sorted(types) or 'none'}"
        + ("" if valid_blocks else " (no valid JSON-LD)"),
        "Add Schema.org JSON-LD for the business (Restaurant, "
        "CafeOrCoffeeShop, Store, LocalBusiness...) with name and url.")

    schema_fields = [
        ("opening_hours", ("openingHours", "openingHoursSpecification"), 2,
         "Add openingHours to the JSON-LD so agents can answer 'are they open?'."),
        ("telephone_in_schema", ("telephone",), 2,
         "Add telephone (international format) to the JSON-LD."),
        ("address_in_schema", ("address",), 1,
         "Add a PostalAddress to the JSON-LD."),
        ("menu_in_schema", ("hasMenu", "menu"), 1,
         "Link the menu from the JSON-LD with hasMenu."),
        ("sameAs_profiles", ("sameAs",), 1,
         "Add sameAs links to the shop's profiles (Instagram, Facebook, "
         "Google Business) so agents can cross-check identity."),
    ]
    for cid, field_names, weight, fix in schema_fields:
        present = any(name in keys for name in field_names)
        add(cid, present, weight,
            "present" if present else "missing in JSON-LD", fix)

    links = page.links
    whatsapp = [l for l in links if "wa.me" in l or "api.whatsapp" in l]
    add("whatsapp_link", bool(whatsapp), 2,
        f"{len(whatsapp)} WhatsApp link(s)",
        "Add a https://wa.me/<number> order/contact link.")
    add("tel_link", any(l.startswith("tel:") for l in links), 1,
        "tap-to-call present" if any(l.startswith("tel:") for l in links)
        else "no tel: link",
        "Add a tel:+<number> link so calling is one tap / one action.")
    maps = [l for l in links if "maps" in l.lower()]
    add("maps_link", bool(maps), 1,
        "directions link present" if maps else "no maps link",
        "Link the shop location (Google Maps / OpenStreetMap) for directions.")

    text = " ".join(page.text_parts)
    price_match = PRICE_RE.search(text)
    add("prices_visible_text", bool(price_match), 1,
        f"e.g. '{price_match.group(0)}'" if price_match
        else "no price+currency pattern in visible text",
        "Print prices as text with a currency (e.g. '2.50 JOD'), not only "
        "inside images; agents cannot read prices baked into photos.")

    if page.images == 0:
        add("image_alt_coverage", True, 1, "no <img> tags on page")
    else:
        coverage = page.images_with_alt / page.images
        add("image_alt_coverage", coverage >= 0.5, 1,
            f"{page.images_with_alt}/{page.images} images have alt text",
            "Give product/menu images meaningful alt text.")

    if site_files is not None:
        site_checks = [
            ("/llms.txt", "llms_txt", 2,
             # Reject SPA fallbacks that serve index.html for every path.
             lambda body: len(body.strip()) >= 20
             and "<html" not in body[:500].lower()
             and "<!doctype" not in body[:500].lower(),
             "Publish /llms.txt: a short plain-text/Markdown summary of the "
             "shop (name, hours, menu link, ordering) for AI agents."),
            ("/robots.txt", "robots_txt", 1,
             lambda body: "user-agent" in body.lower(),
             "Publish /robots.txt so crawlers know what they may read."),
            ("/sitemap.xml", "sitemap_xml", 1,
             lambda body: "<urlset" in body or "<sitemapindex" in body,
             "Publish /sitemap.xml listing the shop's pages."),
        ]
        for path, cid, weight, sane, fix in site_checks:
            file_status, body = site_files.get(path, (None, ""))
            ok = file_status == 200 and sane(body or "")
            add(cid, ok, weight, f"{path} -> {file_status}", fix)

    total = sum(c.weight for c in checks)
    got = sum(c.weight for c in checks if c.ok)
    score = round(100 * got / total) if total else None
    return Report(url=url, final_url=final_url, score=score,
                  verdict="audited", checks=checks)


def audit_url(
    url: str,
    timeout: float = 15.0,
    check_site_files: bool = True,
    fetcher: Fetcher = fetch,
) -> Report:
    """Fetch and audit a live URL. Fetch failure => inconclusive, no score."""
    if not re.match(r"^https?://", url):
        url = "https://" + url
    status, final_url, body = fetcher(url, timeout)
    if status is None:
        return Report(url=url, final_url=final_url, score=None,
                      verdict="inconclusive_fetch_failed",
                      detail=body[:300])
    site_files = None
    if check_site_files:
        origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(final_url))
        site_files = {}
        for path in ("/llms.txt", "/robots.txt", "/sitemap.xml"):
            file_status, _, file_body = fetcher(origin + path, min(timeout, 10.0))
            site_files[path] = (file_status, file_body)
    return audit_html(body, url, final_url=final_url, status=status,
                      site_files=site_files)


def render_text(report: Report) -> str:
    lines = [f"Agent-Ready Shop Checker — {report.final_url}"]
    if report.score is None:
        lines.append("Verdict: INCONCLUSIVE (fetch failed; no score invented)")
        if report.detail:
            lines.append(f"Detail: {report.detail}")
        return "\n".join(lines)
    lines.append(
        f"Score: {report.score}/100 "
        f"({report.passed_weight}/{report.total_weight} weighted checks)"
    )
    lines.append("")
    lines.append("Passed:")
    for check in report.checks:
        if check.ok:
            lines.append(f"  [ok]   {check.id} — {check.detail}")
    failed = [c for c in report.checks if not c.ok]
    if failed:
        lines.append("")
        lines.append("Failed — concrete fixes:")
        for check in failed:
            lines.append(f"  [fail] {check.id} — {check.detail}")
            if check.fix:
                lines.append(f"         fix: {check.fix}")
    lines.append("")
    lines.append(
        "Note: this score only measures machine-readable facts. It does not "
        "promise sales, ranking, or AI recommendations."
    )
    return "\n".join(lines)
