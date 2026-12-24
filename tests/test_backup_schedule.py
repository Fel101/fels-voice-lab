"""Automatic backups: when one is due, which older ones it may remove, and where they go."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import time
import unittest
from unittest import mock

from library_fixture import build_library
from test_system_panel import SystemPanelBase
from voice_lab import library_backup
from voice_lab.backup_schedule import BackupSchedule, drives


class Clock:
    def __init__(self):
        self.now = datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


class ScheduleTests(SystemPanelBase):
    def setUp(self):
        super().setUp()
        self.clock, self.said, self.working, self.count = Clock(), [], False, 0
        self.schedule = self.open(self.root)

    def open(self, root):
        return BackupSchedule(
            root,
            library_backup.Task(),
            self.make,
            busy=lambda: self.working,
            failed=lambda message, first: self.said.append((message, first)),
            now=self.clock,
        )

    def make(self, folder, include, progress):
        """A backup by the real code, under a name a second later each time as real ones have."""
        made = library_backup.create(self.root, folder, include=include, app="Fixture", version="1", progress=progress)
        self.count += 1
        name = f"voice-lab-library-20260302-{self.count:06d}.zip"
        os.replace(made["path"], Path(folder) / name)
        return {**made, "name": name, "path": str(Path(folder) / name)}

    def run_due(self, schedule=None):
        schedule = schedule or self.schedule
        if not schedule.tick():
            return False
        deadline = time.monotonic() + 30
        while schedule.task.status()["status"] == "running":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        return True

    def names(self, folder=None):
        return sorted(path.name[-10:-4] for path in Path(folder or self.backups).glob("*.zip"))

    def test_it_is_off_until_chosen_then_runs_once_a_calendar_day_when_no_model_works(self):
        self.assertFalse(self.run_due())
        self.assertTrue(self.schedule.save({"every": "day", "keep": 2})["due"])
        self.working = True
        self.assertFalse(self.run_due(), "a model is working")
        self.working = False
        self.assertTrue(self.run_due())
        state = self.schedule.state()
        self.assertEqual((state["due"], state["next_at"]), (False, "2026-03-03T00:00:00+00:00"))
        self.clock.now += timedelta(hours=14)
        self.assertFalse(self.run_due(), "23:00 the same day")
        self.clock.now += timedelta(hours=2)
        self.assertTrue(self.run_due(), "01:00 the next day")
        self.schedule.save({"every": "week"})
        self.clock.now += timedelta(days=6)
        self.assertFalse(self.run_due())
        self.clock.now += timedelta(days=1)
        self.assertTrue(self.run_due())
        self.assertEqual(self.names(), ["000002", "000003"], "the oldest is gone")
        self.assertTrue(library_backup.verify(self.backups / "voice-lab-library-20260302-000003.zip")["ok"])

    def test_only_its_own_older_backups_are_removed_and_only_after_a_good_one(self):
        mine = self.make_backup()["name"]
        self.schedule.save({"every": "day", "keep": 1})
        self.assertTrue(self.run_due())
        self.clock.now += timedelta(days=1)
        good, self.schedule.make = self.schedule.make, lambda *_: (_ for _ in ()).throw(library_backup.BackupError("No room."))
        self.assertTrue(self.run_due())
        self.assertEqual(self.schedule.state()["problem"], "No room.")
        self.assertEqual(self.said, [("No room.", True)])
        self.assertEqual(self.names(), sorted(["000001", mine[-10:-4]]), "a failed one costs no backup")
        self.assertFalse(self.run_due(), "it waits an hour before it tries again")
        self.clock.now += timedelta(hours=1)
        self.assertTrue(self.run_due())
        self.assertEqual(self.said[1:], [("No room.", False)], "it is said once, not every hour")
        self.schedule.make = good
        self.clock.now += timedelta(hours=1)
        self.assertTrue(self.run_due())
        self.assertIsNone(self.schedule.state()["problem"])
        self.assertEqual(self.names(), sorted(["000002", mine[-10:-4]]))
        self.assertEqual({row["name"] for row in self.schedule.list()}, {mine, "voice-lab-library-20260302-000002.zip"})

    def test_a_folder_elsewhere_is_tried_first_and_older_ones_stay_listed_and_counted(self):
        self.schedule.save({"every": "day", "keep": 2})
        self.run_due()
        other = self.base / "other drive" / "backups"
        state = self.schedule.save({"folder": f'"{other}"'})
        self.assertEqual((state["folder"], state["reachable"]), (str(other), True))
        self.clock.now += timedelta(days=1)
        self.run_due()
        self.assertEqual((self.names(), self.names(other)), (["000001"], ["000002"]))
        self.assertEqual([row["folder"] for row in self.schedule.list()], [str(other), str(self.backups)])
        self.assertEqual(self.schedule.find("voice-lab-library-20260302-000001.zip").parent, self.backups)
        self.clock.now += timedelta(days=1)
        self.run_due()
        self.assertEqual((self.names(), self.names(other)), ([], ["000002", "000003"]))
        away = other.with_name("away")
        other.rename(away)  # its drive is unplugged
        self.assertFalse(self.schedule.state()["reachable"])
        self.clock.now += timedelta(days=1)
        self.run_due()
        self.assertIn("cannot be reached", self.schedule.state()["problem"])
        self.assertFalse(other.exists(), "it does not make a folder where the drive was")
        away.rename(other)
        self.schedule.save({"folder": ""})
        self.assertIsNone(self.schedule.state()["problem"])
        self.run_due()
        self.assertEqual((self.names(), self.names(other)), (["000004"], ["000003"]))

    def test_folders_that_cannot_hold_backups_are_refused_with_the_reason(self):
        for folder, words in (
            ("Backups", "full path"),
            (str(self.root / "data" / "cast" / "copies"), "inside data/cast"),
            (str(self.base / "a file" / "x"), "cannot be written"),
        ):
            (self.base / "a file").touch()
            with self.subTest(folder), self.assertRaisesRegex(library_backup.BackupError, words):
                self.schedule.save({"folder": folder})
        for bad in (
            {},
            {"every": "hour"},
            {"every": ["day"]},
            {"keep": 0},
            {"keep": True},
            {"include": ["models"]},
            {"other": 1},
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.schedule.save(bad)
        self.assertEqual(self.schedule.state()["folder"], "")
        self.schedule.save({"folder": str(self.backups)})
        self.assertEqual(self.schedule.state()["folder"], "", "the library's own folder is the default one")

    def test_a_copy_of_the_library_leaves_the_first_ones_backups_alone(self):
        self.schedule.save({"every": "day", "keep": 1, "folder": str(self.base / "shared")})
        self.run_due()
        copy = self.base / "copy"
        build_library(copy)
        (copy / "data" / "ui").mkdir(parents=True, exist_ok=True)
        (copy / "data" / "ui" / "backups.json").write_bytes((self.root / "data" / "ui" / "backups.json").read_bytes())
        second = self.open(copy)
        self.assertEqual((second.state()["every"], second.state()["last_at"]), ("day", None))
        self.run_due(second)
        self.run_due(second)
        self.assertEqual(self.names(self.base / "shared"), ["000001", "000002"])

    def test_a_damaged_settings_file_means_the_defaults(self):
        path = self.root / "data" / "ui" / "backups.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        for text in (
            "{",
            "[]",
            '{"every": "always", "keep": "9", "folder": "x", "include": 3, "made": [1, {"name": "..", "folder": "C:"}]}',
        ):
            path.write_text(text, encoding="utf-8")
            state = self.schedule.state()
            self.assertEqual((state["every"], state["keep"], state["folder"]), ("off", 5, ""))
            self.assertFalse(self.schedule.tick())

    def test_the_drives_offered_are_there_and_have_room_to_report(self):
        for row in drives():
            self.assertTrue(Path(row["drive"]).exists())
            self.assertGreaterEqual(row["free_bytes"], 0)
            self.assertTrue(row["folder"].startswith(row["drive"]))


class ScheduleRouteTests(SystemPanelBase):
    def test_the_choices_are_saved_and_the_next_backup_goes_there(self):
        folder = self.base / "elsewhere"
        status, answer = self.call(
            "/api/system/backups/schedule", {"every": "week", "keep": 3, "folder": str(folder), "include": ["voices"]}
        )
        self.assertEqual(status, 200, answer)
        name = self.run_job("/api/system/backups", {"include": []})["result"]["name"]
        listing = self.call("/api/system/backups")[1]
        self.assertEqual((listing["folder"], [row["folder"] for row in listing["backups"]]), (str(folder), [str(folder)]))
        self.assertEqual((listing["schedule"]["every"], listing["schedule"]["keep"]), ("week", 3))
        self.assertTrue(self.run_job("/api/system/backups/verify", {"name": name})["result"]["ok"])
        report = self.call("/api/system")[1]["backups"]
        self.assertEqual((report["folder"], report["count"]), (str(folder), 1))
        self.assertEqual(self.call("/api/system/backups/schedule", {"folder": "Backups"})[0], 400)

    def test_delete_removes_that_backup_and_nothing_else(self):
        first, second = self.make_backup()["name"], self.make_backup()["name"]
        note = self.backups / "notes.txt"
        note.write_text("mine", encoding="utf-8")
        for bad in ("notes.txt", "../data/cast/cast.sqlite3", "", None, "voice-lab-library-20200101-000000.zip"):
            with self.subTest(bad):
                self.assertEqual(self.call("/api/system/backups/delete", {"name": bad})[0], 400)
        gone = []

        def discard(path):
            gone.append(Path(path).name)
            os.remove(path)

        with mock.patch("voice_lab.fels_suite._recycle", discard):
            status, answer = self.call("/api/system/backups/delete", {"name": first})
        self.assertEqual((status, answer["deleted"]["name"], gone), (200, first, [first]))
        self.assertEqual(sorted(path.name for path in self.backups.iterdir()), sorted([note.name, second]))
        self.log_text(f"backup deleted on request: {first}")

    def test_the_page_can_read_the_last_log_lines_without_the_home_folder(self):
        self.log.event(f"opened {Path.home() / 'voices'}")
        for number in range(250):
            self.log.event(f"line {number}")
        self.call("/api/system/backups/delete?token=secret", {"name": "words from me"})
        self.log_text("backups/delete")
        log = self.call("/api/system/log")[1]
        self.assertEqual(len(log["lines"]), 200)
        self.assertIn("/api/system/backups/delete 400", log["lines"][-1])
        self.assertNotIn("secret", "".join(log["lines"]))
        self.assertNotIn("words from me", "".join(log["lines"]))
        self.assertNotIn(str(Path.home()), "".join(log["lines"]) + log["file"])


if __name__ == "__main__":
    unittest.main()
