"""Reset the local SQLite database: delete file -> migrate to head -> seed.

    uv run python scripts/reset_db.py

DATABASE_URL is honoured when it is a SQLite file URL; non-file databases
are migrated and seeded after ``alembic downgrade base`` instead of unlinking.
"""

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


def _sqlite_file(url: str) -> Path | None:
    if not url.startswith("sqlite://"):
        return None
    remainder = url[len("sqlite://"):]  # ./rel.db (relative) or /abs/path.db (absolute)
    if remainder in ("", "/:memory:", ":memory:"):
        return None
    if remainder.startswith("/"):
        return Path(remainder)
    return BACKEND_DIR / remainder


def _resolve_url(url: str) -> str:
    if url.startswith("sqlite:///./"):
        return f"sqlite:///{BACKEND_DIR / url[len('sqlite:///./'):]}"
    return url


def main() -> int:
    url = _resolve_url(os.environ.get("DATABASE_URL") or f"sqlite:///{BACKEND_DIR / 'acme_hr.db'}")
    db_file = _sqlite_file(url)
    env = {**os.environ, "DATABASE_URL": url}

    if db_file is not None:
        for candidate in (db_file, Path(str(db_file) + "-wal"), Path(str(db_file) + "-shm"), Path(str(db_file) + "-journal")):
            candidate.unlink(missing_ok=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, env=env, check=True)
    else:
        subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], cwd=BACKEND_DIR, env=env, check=True)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, env=env, check=True)

    sys.path.insert(0, str(BACKEND_DIR / "scripts"))
    from sqlalchemy.orm import Session

    import seed as seed_module
    from app.db import build_engine

    engine = build_engine(url)
    with Session(engine) as db:
        seed_module.seed_database(db)
    print("Database reset, migrated, and seeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
