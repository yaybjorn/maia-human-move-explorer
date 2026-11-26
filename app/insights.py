"""Private reporting snapshot: Studio superadministrators only."""

import json
import os
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import JSONResponse

SNAPSHOT = Path(
    os.getenv("GGM_INSIGHTS_SNAPSHOT", "/var/lib/maia-human-move-explorer/insights/snapshot.json")
)


async def require_reporting_access(request, authenticate):
    session = await authenticate(request, "session")
    if not session.get("authenticated") or "superadmin" not in (session.get("user") or {}).get(
        "roles", []
    ):
        raise HTTPException(403, "Reporting access required")


async def read_insights(request, authenticate):
    await require_reporting_access(request, authenticate)
    try:
        if SNAPSHOT.stat().st_size > 5_000_000:
            raise ValueError("oversized snapshot")
        data = json.loads(SNAPSHOT.read_text())
        if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
            raise TypeError("invalid snapshot")
    except (OSError, ValueError, TypeError):
        raise HTTPException(503, "Reporting data is unavailable") from None
    return JSONResponse(
        data, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive"}
    )
