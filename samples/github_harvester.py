# Excerpted from MNEMO (private repo).
# See ARCHITECTURE.md for full system context.

"""GitHub harvester adapter — wraps connectors/github_harvest.py."""
from __future__ import annotations
import hashlib
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from connectors.protocol import HarvestResult
from connectors.harvesters._api import bulk_ingest


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class GitHubHarvester:
    name = "github"

    def harvest(self, state: dict, force: bool = False, dry_run: bool = False) -> HarvestResult:
        t0 = time.time()
        repo_root = Path(__file__).resolve().parents[2]
        delta_file = repo_root / "outputs" / "raw" / "github-events.jsonl"
        prior_hash = state.get("output_hash") if not force else None

        # Sprint 1.5: cache-based fetch. The container has no `gh` CLI, so
        # the operator pre-fetches repo lists locally and either ships them
        # to sec as a mount (`/srv/cache/gh/`) or keeps them in-repo
        # (`cache/gh/`). If neither cache dir is populated, skip cleanly —
        # this is the expected path inside the container until the operator
        # arranges either local-only execution or a populated mount.
        cache_candidates = [
            repo_root / "cache" / "gh",
            Path("/srv/cache/gh"),
        ]
        cache_dir = next(
            (p for p in cache_candidates if (p / "_creatmanceo-repos.json").exists()),
            None,
        )
        if cache_dir is None:
            return HarvestResult(
                name=self.name, events_emitted=0, new_state=state,
                skipped=True, duration_seconds=time.time() - t0,
            )

        cmd = [
            sys.executable,
            str(repo_root / "connectors" / "github_harvest.py"),
            "--cache-dir", str(cache_dir),
        ]
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=900,
            )
        except subprocess.TimeoutExpired:
            return HarvestResult(name=self.name, events_emitted=0, new_state=state,
                                 error="timeout after 900s",
                                 duration_seconds=time.time() - t0)
        if result.returncode != 0:
            return HarvestResult(name=self.name, events_emitted=0, new_state=state,
                                 error=(result.stderr or result.stdout or "")[-500:],
                                 duration_seconds=time.time() - t0)

        n = 0
        skipped = False
        new_hash = prior_hash
        if delta_file.exists():
            jsonl = delta_file.read_text(encoding="utf-8")
            new_hash = hashlib.sha256(jsonl.encode("utf-8")).hexdigest()
            if new_hash == prior_hash:
                skipped = True
            elif not dry_run and jsonl.strip():
                try:
                    res = bulk_ingest(jsonl)
                    n = res.get("inserted", 0)
                except Exception as e:
                    return HarvestResult(name=self.name, events_emitted=0, new_state=state,
                                         error=f"bulk_ingest failed: {e}",
                                         duration_seconds=time.time() - t0)
            else:
                skipped = True
        else:
            skipped = True

        new_state = {**state, "last_run_ts": _now_iso(),
                     "output_hash": new_hash, "last_event_count": n}
        return HarvestResult(name=self.name, events_emitted=n, new_state=new_state,
                             skipped=skipped, duration_seconds=time.time() - t0)
