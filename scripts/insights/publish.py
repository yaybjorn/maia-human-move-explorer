#!/usr/bin/env python3
"""Transfer the pre-aggregated snapshot to a private, atomic service-owned file."""

import os
import subprocess
import sys
from pathlib import Path

snapshot = Path("/Users/odin/.openclaw/workspace/data/ggm-insights-private/snapshot.json")
remote = """sudo install -d -m 700 -o maia -g maia /var/lib/maia-human-move-explorer/insights && sudo -u maia sh -c 'umask 077; d=/var/lib/maia-human-move-explorer/insights; t=$(mktemp "$d/.incoming.XXXXXXXX") || exit 1; trap "rm -f $t" EXIT; cat > "$t" && mv -f "$t" "$d/snapshot.json"' """
try:
    data = snapshot.read_bytes()
    if not data or len(data) > 5_000_000:
        raise ValueError("invalid snapshot size")
    result = subprocess.run(
        [
            "gcloud",
            "--configuration=fablelabs",
            "compute",
            "ssh",
            "fablelabs-web-1",
            "--zone=europe-north1-a",
            "--command",
            remote,
        ],
        input=data,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "CLOUDSDK_PYTHON": "/opt/homebrew/bin/python3.12"},
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("snapshot transfer failed")
    print("Private snapshot published")
except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
    print("Private snapshot unavailable or transfer failed", file=sys.stderr)
    sys.exit(1)
