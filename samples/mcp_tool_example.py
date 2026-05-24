# Excerpted from MNEMO (private repo).
# See ARCHITECTURE.md for full system context.

"""Example MCP tool: mnemo_recall — semantic recall from MNEMO.

This is a single tool extracted from the full MCP server to illustrate
how MNEMO tools are defined using FastMCP's @mcp.tool() decorator.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from mcp.server.fastmcp import FastMCP

# In the full server, these are imported from internal modules:
#   from .api import MnemoClient
#   from .cache import TTLCache
#   from .config import Config

mcp = FastMCP("mnemo")

# Initialization helpers (simplified from full server)
_config = None
_client = None
_cache = None


def _init():
    """Initialize client, cache, and config from environment."""
    global _config, _client, _cache
    # In production: Config.from_env(), MnemoClient(config), TTLCache(config.cache_path)
    return _client, _cache, _config


def _cache_key(prefix: str, params: dict) -> str:
    canonical = json.dumps(params, sort_keys=True, ensure_ascii=False)
    return f"{prefix}:{hashlib.sha256(canonical.encode()).hexdigest()[:16]}"


@mcp.tool()
async def mnemo_recall(
    query: str,
    limit: int = 10,
    project: str | None = None,
    salience_min: float = 0.5,
    include_low: bool = False,
    format: str = "text",
) -> list[dict] | dict:
    """Semantic recall from MNEMO. Returns top events ranked by cosine
    similarity x time-decay x salience. Use this for "what did I decide/do
    about X" questions where the user expects citations.

    Args:
        query: free-text question (Russian or English OK)
        limit: 1-100 results (default 10)
        project: optional project slug filter
        salience_min: 0.0-1.0 (default 0.5; lower for full-fidelity)
        include_low: include graph notes (salience 0.10) if True
        format: "text" (default, list of events) or "voice" (single
                {"say": "..."} dict, <=140 chars Russian sentence)
    """
    client, cache, cfg = _init()
    params: dict[str, Any] = {
        "q": query,
        "limit": limit,
        "salience_min": salience_min,
        "include_low": include_low,
        "format": format,
    }
    if project:
        params["project"] = project
    key = _cache_key("recall", params)
    if (cached := await cache.get(key)) is not None:
        return cached
    result = await client.recall(**params)
    await cache.set(key, result, cfg.cache_ttl_seconds)
    return result
