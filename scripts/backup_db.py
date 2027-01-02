"""Safe copy of the SQLite database, even while the app is running: python scripts/backup_db.py"""
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

source = Path(sys.argv[1] if len(sys.argv) > 1 else "cod_agent.db")
if not source.exists():
    sys.exit(f"Database not found: {source}")
target = Path("backups") / f"{source.stem}-{datetime.now():%Y%m%d-%H%M%S}.db"
target.parent.mkdir(exist_ok=True)
with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
    src.backup(dst)
print(f"Saved {target}")
