"""Recent clips: the last clips made in Model studio, kept with the library so that they are still there when the window, whose
browser storage goes when it closes, opens again.

Each clip is a WAV and a JSON of the same name in out/recent-clips. The name begins with the time the clip was made, so the
names sort by age. The JSON is written last: a WAV without one is a clip that was never finished, and is not listed. Only the
newest KEPT stay. They are not in a backup; a clip worth keeping is saved as a WAV or as a Cast voice."""

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

KEPT = 20
MAX_CLIP_BYTES = 64 * 1024 * 1024
FOLDER = ("out", "recent-clips")
CLIP_ID = re.compile(r"\d{15}-[0-9a-f]{12}")


class RecentClips:
    def __init__(self, library_root):
        self.folder = Path(library_root).joinpath(*FOLDER)
        self.lock = threading.Lock()

    def save(self, audio, metadata, now=None):
        """Keep one clip: its WAV bytes, and {"request", "meta", "created_at"}: what was asked for, the line shown under it
        and, for a clip that is moved here from a browser, when it was made (milliseconds since 1970)."""
        request, meta = metadata.get("request"), metadata.get("meta")
        if not isinstance(request, dict) or not all(isinstance(request.get(key), str) for key in ("engine", "text")):
            raise ValueError("Send what the clip was made from as request, with its engine and text.")
        if not isinstance(meta, str):
            raise ValueError("Send the line shown under the clip as meta.")
        if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise ValueError("A recent clip must be a WAV.")
        now = int(time.time() * 1000) if now is None else now
        made = metadata.get("created_at", now)
        if type(made) is not int or not 0 < made <= now + 60_000:
            raise ValueError("created_at must be a time that has passed, in milliseconds since 1970.")
        clip_id = f"{made:015d}-{uuid.uuid4().hex[:12]}"
        record = {"schema_version": 1, "id": clip_id, "created_at": made, "request": request, "meta": meta}
        with self.lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._write(f"{clip_id}.wav", audio)
            self._write(f"{clip_id}.json", json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
            self._trim()
        return self._shown(record)

    def list(self):
        """The clips, oldest first, as the page adds them. A clip whose files are damaged or gone is left out."""
        clips = []
        for clip_id in self._ids(".json"):
            try:
                record = json.loads((self.folder / f"{clip_id}.json").read_text(encoding="utf-8"))
                if self.audio_path(clip_id) and isinstance(record["request"]["text"], str) and isinstance(record["meta"], str):
                    clips.append(self._shown({**record, "id": clip_id}))
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                continue
        return clips[-KEPT:]

    def audio_path(self, clip_id):
        """The clip's WAV, or None. Only a name this module gives is looked for, so an id never leads out of the folder."""
        path = self.folder / f"{clip_id}.wav"
        return path if CLIP_ID.fullmatch(clip_id) and path.is_file() else None

    def _shown(self, record):
        made = datetime.fromtimestamp(record["created_at"] / 1000, timezone.utc).isoformat(timespec="milliseconds")
        return {
            "id": record["id"],
            "created_at": made,
            "request": record["request"],
            "meta": record["meta"],
            "audio_url": f"/api/recent-clips/{record['id']}/audio",
        }

    def _ids(self, suffix):
        if not self.folder.is_dir():
            return []
        return sorted(path.stem for path in self.folder.iterdir() if path.suffix == suffix and CLIP_ID.fullmatch(path.stem))

    def _write(self, name, data):
        temporary = self.folder / f"{name}.tmp"
        temporary.write_bytes(data)
        os.replace(temporary, self.folder / name)

    def _trim(self):
        """Remove all but the newest clips. One that Windows holds open, because it is being played, goes the next time."""
        for clip_id in sorted(set(self._ids(".json") + self._ids(".wav")))[:-KEPT]:
            for suffix in (".json", ".wav"):
                try:
                    (self.folder / f"{clip_id}{suffix}").unlink(missing_ok=True)
                except OSError:
                    pass
