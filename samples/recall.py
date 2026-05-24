# Excerpted from MNEMO (private repo).
# See ARCHITECTURE.md for full system context.

"""GET /recall — semantic search with cosine + time-decay re-ranking (S3.2)."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text as sql_text
from sqlalchemy.orm import Session

from ..auth import require_scope
from ..db import get_db
from ..embeddings import get_embedder
from ..models import Event, EventEmbedding
from ..privacy import privacy_filter_for_scope
from ..schemas import EventOut
from .events import _project_match

router = APIRouter(tags=["recall"])

_dep_read = require_scope("read.public")

# 2-year half-life per design doc.
TIME_DECAY_HALFLIFE_DAYS = 730.0


def _cosine(a: list[float], b: list[float]) -> float:
    """Both inputs assumed L2-normalized — cosine == dot product."""
    return sum(x * y for x, y in zip(a, b))


def _time_decay_factor(event_ts: datetime, now: datetime) -> float:
    age_days = max(0.0, (now - event_ts).total_seconds() / 86400.0)
    return math.exp(-age_days / TIME_DECAY_HALFLIFE_DAYS)


@router.get("/recall", response_model=None)
def recall(
    q: str,
    project: str | None = None,
    type: str | None = None,
    limit: int = Query(default=10, ge=1, le=100),
    salience_min: float = Query(default=0.5, ge=0.0, le=1.0),
    include_low: bool = False,
    include_superseded: bool = False,
    candidate_pool: int = Query(
        default=100,
        ge=10,
        le=1000,
        description="how many top-cosine candidates to retrieve before re-rank",
    ),
    format: str = Query(default="text", regex="^(text|voice)$"),
    scope: str = Depends(_dep_read),
    db: Session = Depends(get_db),
) -> Any:
    if not q.strip():
        if format == "voice":
            return {"say": "Не нашёл релевантных записей."}
        return []

    embedder = get_embedder()
    query_vec = embedder.embed(q)
    allowed_privacy = privacy_filter_for_scope(scope)

    dialect = db.get_bind().dialect.name
    candidates: list[tuple[Event, float]] = []  # (event, cosine similarity)

    if dialect == "postgresql":
        # pgvector cosine_distance: smaller = more similar. Filter privacy +
        # salience + supersedes BEFORE the vector join so PG can use the
        # standard indexes before vector scan.
        stmt = (
            select(
                Event,
                EventEmbedding.embedding.cosine_distance(query_vec).label("dist"),
            )
            .join(EventEmbedding, EventEmbedding.event_id == Event.id)
            .where(Event.privacy.in_(allowed_privacy))
        )
        if not include_low:
            stmt = stmt.where(Event.salience >= salience_min)
        if not include_superseded:
            stmt = stmt.where(Event.superseded_by.is_(None))
        if project:
            stmt = stmt.where(_project_match(db, project))
        if type:
            stmt = stmt.where(Event.type == type)
        stmt = stmt.order_by(sql_text("dist")).limit(candidate_pool)
        for row in db.execute(stmt).all():
            event, dist = row[0], row[1]
            # cosine_distance = 1 - cosine_similarity for normalized vectors
            similarity = 1.0 - float(dist)
            candidates.append((event, similarity))
    else:
        # SQLite: full join scan + Python cosine. Same pre-filters for
        # correctness parity.
        stmt = (
            select(Event, EventEmbedding)
            .join(EventEmbedding, EventEmbedding.event_id == Event.id)
            .where(Event.privacy.in_(allowed_privacy))
        )
        if not include_low:
            stmt = stmt.where(Event.salience >= salience_min)
        if not include_superseded:
            stmt = stmt.where(Event.superseded_by.is_(None))
        if project:
            stmt = stmt.where(_project_match(db, project))
        if type:
            stmt = stmt.where(Event.type == type)
        for event, emb in db.execute(stmt).all():
            sim = _cosine(query_vec, list(emb.embedding))
            candidates.append((event, sim))

    now = datetime.now(timezone.utc)

    def _score(pair: tuple[Event, float]) -> float:
        event, sim = pair
        event_ts = event.ts
        if event_ts.tzinfo is None:
            event_ts = event_ts.replace(tzinfo=timezone.utc)
        decay = _time_decay_factor(event_ts, now)
        return sim * (event.salience or 0.5) * decay

    candidates.sort(key=_score, reverse=True)
    top = candidates[:limit]
    if format == "voice":
        if not top:
            return {"say": "Не нашёл релевантных записей."}
        ev, _ = top[0]
        year = ev.ts.year
        proj = ev.projects[0] if ev.projects else "general"
        say = f"В {year} по {proj}: {ev.summary}"[:140]
        return {"say": say}
    return [EventOut.model_validate(e, from_attributes=True) for e, _ in top]
