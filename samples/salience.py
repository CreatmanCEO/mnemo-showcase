# Excerpted from MNEMO (private repo).
# See ARCHITECTURE.md for full system context.

"""Source-typed salience defaults. See docs/plans/2026-05-14-mnemo-roadmap-design.md §2."""
from __future__ import annotations

SALIENCE_BY_TYPE_AND_SOURCE: dict[tuple[str, str], float] = {
    ("release", "github"): 0.95,
    ("pr_merged", "github"): 0.85,
    ("commit", "github"): 0.55,
    ("decision", "chat"): 0.70,
    ("chat", "chat"): 0.40,
    ("note", "chat"): 0.35,  # lowered from 0.45 per data-quality feedback
    ("deploy", "ssh"): 0.60,
    ("note", "graph"): 0.10,
    ("note", "manual"): 0.80,
}

DEFAULT_SALIENCE = 0.50


def derive_source(evidence_links: list[str]) -> str:
    """Infer source bucket from the first evidence link's URI scheme."""
    if not evidence_links:
        return "manual"
    link = evidence_links[0]
    if link.startswith("github://"):
        return "github"
    if link.startswith("chat://"):
        return "chat"
    if link.startswith("graph://"):
        return "graph"
    if link.startswith("ssh://"):
        return "ssh"
    return "manual"


def default_salience(event_type: str, evidence_links: list[str]) -> float:
    source = derive_source(evidence_links)
    return SALIENCE_BY_TYPE_AND_SOURCE.get((event_type, source), DEFAULT_SALIENCE)
