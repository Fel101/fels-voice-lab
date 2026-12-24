"""Where backups go, and automatic ones: every day or every week while the Lab is open, keeping the last few.

The choices live in data/ui/backups.json beside the page's other preferences. An automatic backup is made and checked by
library_backup.create, like one made by hand. Only then is an older automatic one removed, and only a file this schedule wrote
itself for this library: a backup made by hand is never removed here. A copy of the library that is opened somewhere else (a
restored backup, say) keeps the schedule but starts its own list, so it leaves the first library's backups alone.
"""

import json
import os
import tempfile
import threading
from datetime import datetime, time, timedelta
from pathlib import Path

from voice_lab import library_backup
from voice_lab.library_backup import BackupBusy, BackupError

EVERY = {"off": None, "day": 1, "week": 7}
KEEP_MIN, KEEP_MAX, KEEP_DEFAULT = 1, 30, 5
FOLDER_ON_A_DRIVE = "Fel's Voice Lab backups"
LOOK_SECONDS = 60
RETRY = timedelta(hours=1)


def drives():
    """The computer's own and removable drives with their free space, on Windows. Network drives are left out: one that is
    away takes many seconds to say so."""
    if os.name != "nt":
        return []
    import ctypes
    import shutil

    kernel = ctypes.windll.kernel32
    found = []
    present = kernel.GetLogicalDrives()
    for index in range(26):
        root = f"{chr(65 + index)}:\\"
        if not present >> index & 1 or kernel.GetDriveTypeW(root) not in (2, 3):  # removable, fixed
            continue
        try:
            free = shutil.disk_usage(root).free
        except OSError:  # a card reader with no card
            continue
        found.append({"drive": root, "folder": root + FOLDER_ON_A_DRIVE, "free_bytes": free})
    return found


def _device(path):
    """The drive a folder is on, from the nearest part of it that exists; None when no part does."""
    for place in (path, *path.parents):
        try:
            return place.stat().st_dev
        except OSError:
            continue
    return None


class BackupSchedule:
    """`task` is the Lab's one library_backup.Task, `make(folder, include, progress)` writes a backup and returns its row,
    `busy()` says whether a model is working, and `failed(message, first)` is told when an automatic backup did not
    succeed: `first` is false while the last one had failed too."""

    def __init__(self, library_root, task, make, *, busy=lambda: False, failed=lambda message, first: None, now=None):
        self.library_root = Path(library_root)
        self.default_folder = self.library_root / library_backup.BACKUP_FOLDER
        self.path = self.library_root / "data" / "ui" / "backups.json"
        self.task, self.make, self.busy, self.failed = task, make, busy, failed
        self.now = now or (lambda: datetime.now().astimezone())
        self._lock = threading.RLock()
        self._closed = threading.Event()
        self._thread = None

    # ---- the saved choices

    def _read(self):
        """The saved choices, each one valid or its default."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        keep, include = data.get("keep"), data.get("include")
        folder = data.get("folder")
        saved = {
            "every": data["every"] if data.get("every") in EVERY else "off",
            "keep": keep if type(keep) is int and KEEP_MIN <= keep <= KEEP_MAX else KEEP_DEFAULT,
            "folder": folder if isinstance(folder, str) and folder and Path(folder).is_absolute() else "",
            "include": [key for key in library_backup.OPTIONAL if key in include]
            if isinstance(include, list)
            else list(library_backup.OPTIONAL),
            "library": str(self.library_root),
            "last_at": None,
            "problem": None,
            "problem_at": None,
            "made": [],
        }
        if data.get("library") == saved["library"]:
            for key in ("last_at", "problem", "problem_at"):
                saved[key] = data[key] if isinstance(data.get(key), str) else None
            saved["made"] = [
                {"folder": row["folder"], "name": row["name"]}
                for row in data.get("made") or []
                if isinstance(row, dict)
                and isinstance(row.get("folder"), str)
                and isinstance(row.get("name"), str)
                and library_backup.NAME.fullmatch(row["name"])
            ]
        return saved

    def _write(self, saved):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, prefix="backups-", suffix=".tmp", delete=False
            ) as output:
                temporary = Path(output.name)
                output.write(json.dumps(saved, indent=1) + "\n")
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def save(self, data):
        """Change the choices named in `data` (every, keep, folder, include). The folder is made and tried first."""
        names = {"every", "keep", "folder", "include"}
        if not isinstance(data, dict) or not data or not set(data) <= names:
            raise ValueError("Send every, keep, folder or include.")
        if "every" in data and (not isinstance(data["every"], str) or data["every"] not in EVERY):
            raise ValueError("every must be off, day or week.")
        if "keep" in data and (type(data["keep"]) is not int or not KEEP_MIN <= data["keep"] <= KEEP_MAX):
            raise ValueError(f"keep must be a whole number from {KEEP_MIN} to {KEEP_MAX}.")
        if "include" in data:
            if not isinstance(data["include"], list) or not all(isinstance(item, str) for item in data["include"]):
                raise ValueError("include must be a list of section names.")
            library_backup.chosen_sections(data["include"])
        change = dict(data)
        if "folder" in data:
            change["folder"] = self._usable_folder(data["folder"])
        with self._lock:
            saved = {**self._read(), **change}
            if change.keys() & {"every", "folder", "include"}:
                saved["problem"] = saved["problem_at"] = None  # what stopped the last one may be what was just changed
            self._write(saved)
        return self.state()

    def _usable_folder(self, text):
        if not isinstance(text, str) or len(text) > 400:
            raise ValueError("folder must be a folder's full path, or empty for the library's own backups folder.")
        text = text.strip().strip('"')
        if not text:
            return ""
        folder = Path(text)
        if not folder.is_absolute():
            raise BackupError("Write the folder's full path, with its drive, such as E:\\Backups.")
        folder = folder.resolve()
        if folder == self.default_folder.resolve():
            return ""
        library = self.library_root.resolve()
        for section in library_backup.SECTIONS:
            for held in section.folders:
                inside = (library / held).resolve()
                if folder == inside or inside in folder.parents:
                    raise BackupError(
                        f"That folder is inside {held}, which a backup copies. Choose one outside the library folders."
                    )
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                pass
        except OSError as exc:
            raise BackupError(f"Backups cannot be written to {folder}: {exc.strerror or exc}. Nothing was changed.") from exc
        return str(folder)

    # ---- the backups

    def folder(self):
        """Where the next backup goes."""
        chosen = self._read()["folder"]
        return Path(chosen) if chosen else self.default_folder

    def folders(self):
        """Every folder this library's backups may be in: the chosen one, its own, and those automatic ones went to before."""
        saved = self._read()
        places = [Path(saved["folder"]) if saved["folder"] else self.default_folder, self.default_folder]
        places += [Path(row["folder"]) for row in saved["made"]]
        return list(dict.fromkeys(places))

    def list(self):
        rows, seen = [], set()
        for folder in self.folders():
            try:
                found = library_backup.list_backups(folder)
            except OSError:  # its drive went away while it was read
                continue
            rows += [{**row, "folder": str(folder)} for row in found if row["name"] not in seen]
            seen.update(row["name"] for row in found)
        rows.sort(key=lambda row: row["name"], reverse=True)
        return rows[: library_backup.MAX_LISTED]

    def find(self, name):
        """The file for a backup name a caller supplied: a plain backup file name in one of folders()."""
        problem = None
        for folder in self.folders():
            try:
                return library_backup.backup_path(folder, name)
            except BackupError as exc:
                problem = exc
        raise problem

    def delete(self, name, discard):
        """Remove one backup file; `discard(path)` does it. Never while a backup, check or restore runs."""
        if self.task.status().get("status") == "running":
            raise BackupBusy("Wait for the backup, check or restore that is running, then delete it.")
        path = self.find(name)
        try:
            discard(str(path))
        except OSError as exc:
            raise BackupError(f"{name} could not be deleted: {exc.strerror or exc}") from exc
        with self._lock:
            saved = self._read()
            made = [row for row in saved["made"] if (row["folder"], row["name"]) != (str(path.parent), name)]
            if made != saved["made"]:
                self._write({**saved, "made": made})
        return {"name": name, "folder": str(path.parent)}

    # ---- the schedule

    def _next(self, saved):
        """When the next automatic backup may start: a day or a week after the last one, counted in calendar days."""
        days = EVERY[saved["every"]]
        if days is None:
            return None
        now = self.now()
        try:
            last = datetime.fromisoformat(saved["last_at"]).astimezone(now.tzinfo) if saved["last_at"] else None
        except ValueError:
            last = None
        if last is None or last > now + timedelta(days=1):  # never, or the clock has been put back since
            return now
        return max(datetime.combine(last.date() + timedelta(days=days), time.min, now.tzinfo), last)

    def state(self):
        saved = self._read()
        folder, due = self.folder(), self._next(saved)
        return {
            **{key: saved[key] for key in ("every", "keep", "folder", "include", "last_at", "problem", "problem_at")},
            "default_folder": str(self.default_folder),
            "reachable": folder == self.default_folder or folder.is_dir(),
            "same_drive": _device(folder) == _device(self.library_root),
            "due": due is not None and due <= self.now(),
            "next_at": due.isoformat(timespec="seconds") if due else None,
            "drives": drives(),
        }

    def tick(self):
        """Start the automatic backup if one is due, nothing else is running and no model is working. True when it started."""
        with self._lock:
            saved, now = self._read(), self.now()
            due = self._next(saved)
            if due is None or due > now or not (self.library_root / library_backup.DATABASES["cast"]).is_file():
                return False
            try:
                tried = datetime.fromisoformat(saved["problem_at"]) if saved["problem_at"] else None
            except ValueError:
                tried = None
            if tried is not None and timedelta(0) <= now - tried < RETRY:
                return False
            if self.busy():
                return False
            try:
                self.task.start("backup", "Backing up the library", self._automatic)
            except BackupBusy:
                return False
            return True

    def _automatic(self, progress):
        saved = self._read()
        folder = Path(saved["folder"]) if saved["folder"] else self.default_folder
        try:
            if saved["folder"] and not folder.is_dir():
                raise BackupError(f"The backup folder {folder} cannot be reached. Is its drive connected?")
            result = self.make(folder, saved["include"], progress)
        except Exception as exc:
            message = str(exc) if isinstance(exc, BackupError) else f"{type(exc).__name__}: {exc}"
            with self._lock:
                first = self._read()["problem"] is None
                self._write({**self._read(), "problem": message, "problem_at": self.now().isoformat(timespec="seconds")})
            self.failed(message, first)
            raise
        with self._lock:
            saved = self._read()
            made = [*saved["made"], {"folder": str(folder), "name": result["name"]}]
            made = self._prune(made, saved["keep"])
            self._write(
                {
                    **saved,
                    "made": made,
                    "problem": None,
                    "problem_at": None,
                    "last_at": self.now().isoformat(timespec="seconds"),
                }
            )
        return {**result, "automatic": True}

    @staticmethod
    def _prune(made, keep):
        """Remove the oldest automatic backups past `keep`, and forget those someone else removed. One on a drive that is
        away stays on the list until the drive is back."""
        present = []
        for row in made:
            folder = Path(row["folder"])
            if folder.is_dir() and not (folder / row["name"]).is_file():
                continue
            present.append(row)
        extra = max(0, len(present) - keep)
        kept = []
        for index, row in enumerate(present):
            if index < extra:
                try:
                    (Path(row["folder"]) / row["name"]).unlink()
                    continue
                except OSError:  # open somewhere, or its drive is away: tried again after the next backup
                    pass
            kept.append(row)
        return kept

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="backup-schedule", daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._closed.wait(LOOK_SECONDS):
            try:
                self.tick()
            except Exception as exc:  # a settings file that cannot be written, say: the next look tries again
                self.failed(f"{type(exc).__name__}: {exc}", False)

    def close(self):
        self._closed.set()
