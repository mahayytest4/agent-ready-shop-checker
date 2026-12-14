# Security Policy

## Supported versions

Only the latest release is supported. This is a small, dependency-free CLI;
fixes ship in a new patch release.

## Reporting a vulnerability

Please report security issues privately through GitHub Security Advisories
("Report a vulnerability" on the repository's Security tab) instead of a
public issue. Include the command, the target URL or file, and what
happened. You can expect an acknowledgement within a few days.

## Scope notes

- The checker fetches URLs you give it and three well-known paths on the
  same origin (`/llms.txt`, `/robots.txt`, `/sitemap.xml`). It sends no
  credentials and stores nothing.
- Only audit sites you own or have permission to test. The tool makes a
  handful of plain GET requests, but permission is still your
  responsibility.
- Responses are capped at 2 MB and parsed with the standard library HTML
  parser; fetched content is never executed.
