#!/usr/bin/env python3
"""Keep the source checkout's original CLI invocation available."""

from pathlib import Path
import sys


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from paperproof.cli import main

    raise SystemExit(main())
