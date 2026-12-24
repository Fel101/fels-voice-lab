"""Workspace index for native scenes, dubs and books, and the list of those put away with Archive."""

import json

from voice_lab import book_export
from voice_lab import export_panel
from voice_lab.book_store import Books
from voice_lab.cast_store import now_utc
from voice_lab.scene_store import subtitle_group


def _archived(db):
    """The ids put away with Archive. The table is made by the first one, so an older version opens the library as before."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'archived_projects' AND type = 'table'").fetchone():
        return frozenset()
    return frozenset(row["id"] for row in db.execute("SELECT id FROM archived_projects"))


def _scene_times(rows):
    """When each scene was last saved or rendered."""
    return {row["id"]: max(row["updated_at"], row["last_batch"] or "") for row in rows}


def set_archived(sc, project_id, archived):
    """Put a scene, timed scene or book out of Recent work and the Projects list, or bring it back. Nothing else changes."""
    if not isinstance(archived, bool):
        raise ValueError("archived must be true or false.")
    project_id = sc._validate_scene_id(project_id)
    Books(sc)  # makes the books table of a library that has none
    with sc._connect() as db:
        if not any(
            db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (project_id,)).fetchone() for table in ("scenes", "books")
        ):
            raise KeyError("Project not found.")
        db.execute("CREATE TABLE IF NOT EXISTS archived_projects (id TEXT PRIMARY KEY, archived_at TEXT NOT NULL)")
        if archived:
            db.execute("INSERT OR IGNORE INTO archived_projects(id, archived_at) VALUES (?, ?)", (project_id, now_utc()))
        else:
            db.execute("DELETE FROM archived_projects WHERE id = ?", (project_id,))
    return {"id": project_id, "archived": archived}


def recent_projects(sc):
    """The five most recently saved or rendered projects that are not archived, with imports kept in reading order."""
    with sc._connect() as db:
        archived = _archived(db)
        has_books = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'books' AND type = 'table'").fetchone()
        book_rows = db.execute("SELECT id,document,updated FROM books").fetchall() if has_books else ()
        scene_rows = db.execute(
            """SELECT scenes.id, scenes.name, scenes.created_at, scenes.updated_at, scenes.manifest_json,
                      (SELECT MAX(jobs.updated_at) FROM jobs WHERE jobs.scene_id = scenes.id) AS last_batch
               FROM scenes"""
        ).fetchall()
    scene_times = _scene_times(scene_rows)
    items = []
    chapters = set()
    for row in book_rows:
        book = json.loads(row["document"])
        chapters.update(book["chapters"])
        if row["id"] in archived:
            continue
        stamp = max(row["updated"], *(scene_times.get(scene_id, "") for scene_id in book["chapters"]))
        items.append({"id": row["id"], "title": book["metadata"]["title"], "kind": "book", "updated_at": stamp})
    groups = {}
    for row in scene_rows:
        scene = json.loads(row["manifest_json"])
        if row["id"] in chapters or scene.get("book_id") or row["id"] in archived:
            continue
        timeline = scene.get("timeline", {})
        key = subtitle_group(row, timeline)
        project = {
            "id": row["id"],
            "title": row["name"],
            "kind": "dub" if timeline else "scene",
            "updated_at": scene_times[row["id"]],
        }
        groups.setdefault(key, []).append((timeline.get("source_offset_ms", 0), project))
    for sections in groups.values():
        _position, first = min(sections, key=lambda section: section[0])
        items.append({**first, "updated_at": max(project["updated_at"] for _position, project in sections)})
    items.sort(key=lambda project: project["title"].casefold())
    items.sort(key=lambda project: project["updated_at"], reverse=True)
    return items[:5]


def projects(sc, kind="", query="", include_archived=False):
    if kind not in {"", "scene", "dub", "book"}:
        raise ValueError("Select scene, dub, book, or all projects.")
    query = query.strip().casefold()
    if len(query) > 120:
        raise ValueError("Project searches support up to 120 characters.")
    native = sc.list_scenes(group_subtitles=True)
    by_id = {row["scene_id"]: row for row in native}
    books = Books(sc)
    with sc._connect() as db:
        archived = _archived(db)
        saved = _scene_times(
            db.execute(
                """SELECT id, updated_at, (SELECT MAX(jobs.updated_at) FROM jobs WHERE jobs.scene_id = scenes.id) AS last_batch
                   FROM scenes"""
            )
        )
        saved.update((row["id"], row["updated"]) for row in db.execute("SELECT id, updated FROM books"))
    candidates = []
    if kind in {"", "book"}:
        for row in books.list():
            book = books.get(row["id"])
            parts = [by_id[chapter] for chapter in book["chapters"] if chapter in by_id]
            candidates.append((row["id"], row["title"], "book", parts))
    for row in native:
        item_kind = "dub" if row.get("timeline") else "scene"
        if not row.get("book_id") and kind in {"", item_kind}:
            candidates.append((row["scene_id"], row["name"], item_kind, [row]))
    result = []
    scene_exports = None
    for key, title, item_kind, parts in candidates:
        if key in archived and not include_archived:
            continue
        lines = [line for part in parts for line in part["lines"]]
        if query and not (query in title.casefold() or any(query in line["text"].casefold() for line in lines)):
            continue
        voices = sorted({line["identity_id"] for line in lines})
        selected = sorted(
            {
                take
                for line in lines
                for take in ([line["selected_take_id"]] if line.get("selected_take_id") else [])
                + list((line.get("selected_takes") or {}).values())
            }
        )
        links = []
        if item_kind == "book":
            output = book_export.latest(books, key)
            if output:
                links.append(f"/api/books/{key}/exports/{output['id']}/manifest.json")
        else:
            if scene_exports is None:
                scene_exports = export_panel.list_exports(sc.root)
            for row in scene_exports:
                if row.get("scene_id") == key and row["status"] == "complete":
                    links.append("/out/exports/" + row["name"] + "/manifest.json")
                    break

        latest_job = None
        if parts:
            marks = ",".join("?" for _ in parts)
            with sc._connect() as db:
                latest_job = db.execute(
                    f"SELECT id,scene_id,status FROM jobs WHERE scene_id IN ({marks}) ORDER BY created_at DESC,rowid DESC LIMIT 1",
                    [part["scene_id"] for part in parts],
                ).fetchone()
        result.append(
            {
                "id": key,
                "title": title,
                "kind": item_kind,
                "passages": len(lines),
                "voices": voices,
                "selected_takes": len(selected),
                "selected_take_ids": selected,
                "exports": links,
                "transcript": f"/api/scenes/{key}/export.json" if item_kind == "dub" else None,
                "latest_job_status": latest_job["status"] if latest_job else None,
                "latest_job": (f"/api/scenes/jobs/{latest_job['id']}" if latest_job else None),
                "scene_ids": [part["scene_id"] for part in parts],
                "updated_at": max([saved.get(key, ""), *(saved.get(part["scene_id"], "") for part in parts)]),
                "archived": key in archived,
            }
        )
        if len(result) >= 100:
            break
    return result
