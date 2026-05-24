# Excerpted from MNEMO (private repo).
# See ARCHITECTURE.md for full system context.

"""Harvester Protocol for the Sprint 1 orchestrator.

Each source (github, vps, archive-miner, ...) implements this interface
so the orchestrator can iterate them uniformly.
"""
from __future__ import annotations
from typing import Protocol, runtime_checkable
from dataclasses import dataclass


@dataclass
class HarvestResult:
    name: str                         # harvester id, e.g. "github"
    events_emitted: int               # new events written
    new_state: dict                   # state slice to persist
    log_path: str | None = None       # path to detailed log if any
    skipped: bool = False             # True if nothing to refresh
    error: str | None = None          # populated on failure
    duration_seconds: float = 0.0


@runtime_checkable
class Harvester(Protocol):
    name: str                         # unique identifier

    def harvest(self, state: dict, force: bool = False, dry_run: bool = False) -> HarvestResult:
        """Run the harvester.

        Args:
            state: prior state slice for this harvester (from state.json)
            force: ignore state and rescan from scratch
            dry_run: don't write events, just report what would happen

        Returns:
            HarvestResult with new_state to merge back into state.json.
        """
        ...
