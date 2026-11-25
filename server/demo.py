"""The game server on the demo class's database, for showing the instructor dashboard.

    .venv/Scripts/python -m server.demo              # http://127.0.0.1:8001
    .venv/Scripts/python -m server.demo --port 8002

It plays from the real library (data/library) but logs to data/demo.sqlite, which the demo class
seeder (demo-class, server/demo_class.py) fills. Games played on it (a student tab beside the
dashboard) go into the demo database too, never the real one.
"""

from __future__ import annotations

import argparse
import os

from .demo_class import DEFAULT_DB, ROOT


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args(argv)
    os.environ["GAME_AGENT_DB"] = args.db
    os.environ.setdefault("GAME_AGENT_LIBRARY", str(ROOT / "data" / "library"))
    import uvicorn

    uvicorn.run("server.main:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
