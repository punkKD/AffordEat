import os
import sqlite3
import threading
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# copies of affordeat.db in a "backups" folder next to it (on the NAS:
# nas-data/backups/), so a mistake, a bad update or a damaged file can be undone:
#   daily  one a day, the last BACKUP_DAYS kept (14 unless AFFORDEAT_BACKUP_DAYS says)
#   start  one each time the server starts, before anything in the database is
#          upgraded, and "manual" ones from "Back up now": the last STARTUP_KEPT of each
# SQLite's own backup is used, so a copy taken while someone is using the app is whole.
#
# To restore: stop AffordEat, replace affordeat.db with one of the copies (renamed to
# affordeat.db), and start it again.

FOLDER = "backups"
DAILY, START, MANUAL = "daily", "start", "manual"
STARTUP_KEPT = 5
CHECK_EVERY_SECONDS = 3600


def days_kept() -> int:
    try:
        return max(1, int(os.getenv("AFFORDEAT_BACKUP_DAYS", "14")))
    except ValueError:
        return 14


@dataclass(frozen=True)
class Backup:
    path: Path
    kind: str                 # "daily", "start" or "manual"
    taken: datetime

    def to_json(self):
        return {"name": self.path.name, "kind": self.kind,
                "taken": self.taken.isoformat(timespec="minutes"),
                "size_kb": round(self.path.stat().st_size / 1024)}


class Backups:
    def __init__(self, data_dir, db_file="affordeat.db"):
        self.database = Path(data_dir) / db_file
        self.folder = Path(data_dir) / FOLDER
        self.__lock = threading.Lock()

    # every backup, newest first
    def list(self) -> list[Backup]:
        found = []
        if not self.folder.is_dir():
            return found
        for path in self.folder.glob("affordeat-*.db"):
            # affordeat-2026-12-03.db (daily), affordeat-2026-12-03-1530-start.db
            stem = path.stem.removeprefix("affordeat-")
            kind = next((k for k in (START, MANUAL) if stem.endswith("-" + k)), DAILY)
            try:
                if kind == DAILY:
                    taken = datetime.strptime(stem, "%Y-%m-%d")
                else:
                    taken = datetime.strptime(stem[:-len(kind) - 1], "%Y-%m-%d-%H%M")
            except ValueError:
                continue    # someone else's file: left alone
            found.append(Backup(path, kind, taken))
        return sorted(found, key=lambda backup: backup.path.stat().st_mtime, reverse=True)

    def latest(self) -> Backup | None:
        found = self.list()
        return found[0] if found else None

    # a copy now; returns it, or None when there's no database yet
    def take(self, kind=DAILY, now=None) -> Backup | None:
        if kind not in (DAILY, START, MANUAL):
            raise ValueError(f"Unknown backup kind: {kind}")
        now = now or datetime.now()
        if not self.database.exists():
            return None
        name = (f"affordeat-{now:%Y-%m-%d}.db" if kind == DAILY
                else f"affordeat-{now:%Y-%m-%d-%H%M}-{kind}.db")
        target = self.folder / name
        with self.__lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            partial = target.with_suffix(".partial")
            partial.unlink(missing_ok=True)
            with closing(sqlite3.connect(self.database)) as source, \
                    closing(sqlite3.connect(partial)) as copy:
                source.backup(copy)
                if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("The backup copy didn't check out.")
            os.replace(partial, target)
            self.__prune()
        return Backup(target, kind, now)

    # today's daily backup, unless there is one already
    def take_daily(self, now=None) -> Backup | None:
        now = now or datetime.now()
        if (self.folder / f"affordeat-{now:%Y-%m-%d}.db").exists():
            return None
        return self.take(DAILY, now)

    def __prune(self):
        found = self.list()
        for kind, keep in ((DAILY, days_kept()), (START, STARTUP_KEPT),
                           (MANUAL, STARTUP_KEPT)):
            for old in [backup for backup in found if backup.kind == kind][keep:]:
                old.path.unlink(missing_ok=True)

    # the server: a daily backup, checked every hour, in a background thread
    def start_daily(self, on_error=print) -> threading.Thread:
        stop = threading.Event()

        def run():
            while not stop.is_set():
                try:
                    self.take_daily()
                except (OSError, sqlite3.Error) as error:
                    on_error(f"AffordEat backup failed: {error}")
                stop.wait(CHECK_EVERY_SECONDS)

        thread = threading.Thread(target=run, name="affordeat-backups", daemon=True)
        thread.stop = stop
        thread.start()
        return thread
