"""Safe copy of the SQLite database, even while the app runs:  python -m scripts.backup_db"""
import sqlite3
from datetime import datetime
from pathlib import Path

from app.db import engine

source = engine.url.database
Path("backups").mkdir(exist_ok=True)
target = f"backups/cod-{datetime.now():%Y%m%d-%H%M%S}.db"
with sqlite3.connect(source) as old, sqlite3.connect(target) as new:
    old.backup(new)
print("Saved", target)