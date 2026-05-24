# /recall Endpoint — Worked Example

The `/recall` endpoint is MNEMO's semantic search. It encodes the query with bge-m3, runs an approximate nearest-neighbor search via pgvector, then re-ranks results using time decay and salience boosting.

## Request

```bash
curl -s -H "Authorization: Bearer $MNEMO_TOKEN" \
  "http://127.0.0.1:18080/recall?q=VPN+migration+decision&limit=3&format=json&salience_min=0.5"
```

**Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `q` | string | required | Natural-language query (any language) |
| `limit` | int | 10 | Max results to return |
| `format` | `json` \| `voice` | `json` | `voice` returns a single natural-language summary; `json` returns scored event objects |
| `salience_min` | float | 0.5 | Floor filter — events below this salience are excluded before ranking |

The API is bound to `127.0.0.1:18080` and accessed through an SSH tunnel. Bearer token must have at least `read.public` scope.

---

## Response — `format=voice`

When `format=voice`, the API synthesizes a short spoken-style summary in the operator's language (Russian by default), citing event IDs for traceability.

```bash
curl -s -H "Authorization: Bearer $MNEMO_TOKEN" \
  "http://127.0.0.1:18080/recall?q=VPN+migration+decision&limit=3&format=voice&salience_min=0.5"
```

```json
{
  "say": "По VPN-миграции нашёл три события. 22 мая приняли решение перенести коммерческий VPN на выделенный сервер с 4 ГБ RAM, полностью отделив от лабораторного бота (mnemo://event/a1b2c3d4). 23 мая завершили настройку backup-туннелей на двух резервных нодах (mnemo://event/e5f6a7b8). Ранее, 18 мая, был зафиксирован инцидент с перегрузкой памяти на старом сервере — это и стало триггером миграции (mnemo://event/c9d0e1f2).",
  "events_cited": 3
}
```

The `mnemo://event/<id>` URIs are stable references — Claude can fetch full content via `GET /events/{id}/content`.

---

## Response — `format=json`

```json
[
  {
    "id": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2",
    "ts": "2026-05-22T14:30:00Z",
    "type": "decision",
    "project": "vpn-service",
    "summary": "Decision: migrate commercial VPN to dedicated 4GB node, full separation from lab service",
    "salience": 0.9,
    "confidence": 0.95,
    "score": 0.847,
    "score_components": {
      "cosine": 0.92,
      "time_decay": 0.9997,
      "salience_boost": 0.97
    }
  },
  {
    "id": "e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6",
    "ts": "2026-05-23T11:15:00Z",
    "type": "deploy",
    "project": "infrastructure",
    "summary": "Deployed backup tunnels on two standby nodes with emergency client configs",
    "salience": 0.7,
    "confidence": 0.90,
    "score": 0.691,
    "score_components": {
      "cosine": 0.78,
      "time_decay": 0.9997,
      "salience_boost": 0.91
    }
  },
  {
    "id": "c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0",
    "ts": "2026-05-18T08:45:00Z",
    "type": "incident",
    "project": "vpn-service",
    "summary": "Memory exhaustion on shared node triggered OOM killer, VPN service restarted automatically",
    "salience": 0.8,
    "confidence": 0.85,
    "score": 0.623,
    "score_components": {
      "cosine": 0.71,
      "time_decay": 0.9992,
      "salience_boost": 0.94
    }
  }
]
```

---

## How Ranking Works

The final score for each candidate event is computed as:

```
final_score = cosine_similarity * time_decay * salience_boost
```

### Component breakdown

**cosine_similarity** — Semantic relevance between query and event embedding.

Both the query string and each event's summary+content are encoded with [bge-m3](https://huggingface.co/BAAI/bge-m3) into 1024-dimensional vectors. The cosine similarity (equivalent to dot product on L2-normalized vectors) measures how semantically close the query is to each event. Range: `[0, 1]`.

**time_decay** — Recency bias with a gentle curve.

```python
time_decay = exp(-age_days / 730)
```

This gives a **2-year half-life**: an event from yesterday scores ~0.999, a 1-year-old event scores ~0.62, and a 2-year-old event scores ~0.39. The decay is deliberately slow — MNEMO is a long-term memory system, not a news feed.

| Age | time_decay |
|-----|-----------|
| 1 day | 0.9986 |
| 30 days | 0.9598 |
| 180 days | 0.7813 |
| 365 days | 0.6065 |
| 730 days | 0.3679 |

**salience_boost** — Mild preference for important events.

```python
salience_boost = 0.7 + 0.3 * salience
```

Salience ranges from `0.0` to `1.0` (set per event type with source-specific defaults). This maps to a boost factor between `0.7` and `1.0` — a 30% spread that nudges high-salience events upward without drowning out semantically relevant low-salience ones.

| salience | boost |
|----------|-------|
| 0.3 | 0.79 |
| 0.5 | 0.85 |
| 0.7 | 0.91 |
| 0.9 | 0.97 |
| 1.0 | 1.00 |

### Why multiplicative?

Multiplying the three factors means a result must score well on **all three dimensions** to rank highly. A perfectly relevant but ancient event gets pulled down by time decay. A recent but irrelevant event gets pulled down by cosine similarity. This avoids the failure mode of additive scoring where a single dominant factor can push irrelevant results to the top.

### Pre-filters

Before ranking, two hard filters apply:

1. **salience_min** — Events below the threshold are excluded entirely (default: 0.5)
2. **Privacy scope** — Events are gated by the bearer token's scope (`read.public` sees only `public` events; `read.private` sees all)

These reduce the candidate set before the expensive vector similarity computation runs.
