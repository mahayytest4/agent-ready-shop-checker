"""Agent-Ready Shop Checker: audit shop/menu pages for agent-readable facts."""

from .checker import (
    Check,
    Report,
    __version__,
    audit_html,
    audit_url,
    render_text,
)

__all__ = [
    "Check",
    "Report",
    "__version__",
    "audit_html",
    "audit_url",
    "render_text",
]
