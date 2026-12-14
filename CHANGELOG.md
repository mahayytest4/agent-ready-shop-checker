# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-14

### Fixed

- `/llms.txt` check no longer passes when an SPA host serves its
  `index.html` fallback (status 200, HTML body) for that path — found while
  auditing real menu pages the same day as the first release.

## [0.1.0] - 2026-12-14

### Added

- CLI (`agent-ready-shop-checker`) auditing a shop/menu URL or local HTML
  file, human-readable and `--json` output, `--min-score` CI gate, exit
  code 2 for inconclusive (fetch-failed) audits.
- Checks: HTTPS reachability; Schema.org JSON-LD business type,
  openingHours, telephone, address, hasMenu, sameAs; WhatsApp / tel: /
  maps links; visible prices with currency; `/llms.txt`, `/robots.txt`,
  `/sitemap.xml` presence and content sanity; title, meta description,
  viewport, `lang`, RTL `dir`, image alt coverage.
- Every failed check includes a concrete fix.
- Fixture-based test suite (no network) and GitHub Actions CI.
