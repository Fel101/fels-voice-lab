"""Model studio's recent clips, kept with the library: what is saved and listed, how many stay, and what is refused."""

import base64
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import api_service  # noqa: E402
from voice_lab.recent_clips import KEPT, RecentClips  # noqa: E402

NOW = 1_798_067_540_834
REQUEST = {"engine": "kokoro", "text": "Ouvre la porte, Zoé.", "speed": 1.0}


def wav(words=b"\0\0"):
    return b"RIFF" + (36 + len(words)).to_bytes(4, "little") + b"WAVEfmt " + bytes(20) + b"data" + bytes(4) + words


class RecentClipsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clips = RecentClips(self.root)
        self.folder = self.root / "out" / "recent-clips"

    def save(self, number=0, **more):
        return self.clips.save(wav(b"%04d" % number), {"request": REQUEST, "meta": f"clip {number}", **more}, now=NOW + number)

    def test_a_clip_is_listed_by_a_lab_that_opens_the_library_later(self):
        self.assertEqual(self.clips.list(), [])
        self.assertFalse(self.folder.exists(), "looking makes no folder")
        saved = self.save(7)
        self.assertEqual(saved["created_at"], "2026-12-23T23:12:20.841+00:00")
        later = RecentClips(self.root)
        self.assertEqual(later.list(), [saved])
        self.assertEqual((saved["request"], saved["meta"]), (REQUEST, "clip 7"))
        self.assertEqual(later.audio_path(saved["id"]).read_bytes(), wav(b"0007"))

    def test_the_newest_stay_and_a_moved_clip_takes_its_own_place(self):
        for number in range(KEPT + 3):
            self.save(number)
        self.assertEqual([clip["meta"] for clip in self.clips.list()], [f"clip {number}" for number in range(3, KEPT + 3)])
        self.assertEqual(len(list(self.folder.iterdir())), KEPT * 2, "the older ones' files are gone")
        self.save(100, created_at=NOW + 3)  # made in the same millisecond as clip 3, now the oldest
        self.assertEqual(len(self.clips.list()), KEPT)
        self.assertIn(self.clips.list()[0]["meta"], ("clip 100", "clip 3"))
        self.save(101, created_at=NOW - 5)
        self.assertNotIn("clip 101", [clip["meta"] for clip in self.clips.list()])

    def test_damaged_and_unfinished_clips_are_left_out(self):
        good = self.save(1)
        unfinished, damaged, silent = self.save(2)["id"], self.save(3)["id"], self.save(4)["id"]
        (self.folder / f"{unfinished}.json").unlink()
        (self.folder / f"{damaged}.json").write_text("[1", encoding="utf-8")
        (self.folder / f"{silent}.wav").unlink()
        (self.folder / "notes.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.clips.list(), [good])

    def test_what_is_not_a_clip_is_refused_and_leaves_nothing(self):
        fine = {"request": REQUEST, "meta": ""}
        for audio, metadata in (
            (b"ID3 an mp3 file", fine),
            (b"", fine),
            (wav(), {"meta": ""}),
            (wav(), {"request": {"engine": "kokoro"}, "meta": ""}),
            (wav(), {"request": REQUEST}),
            (wav(), {**fine, "created_at": "yesterday"}),
            (wav(), {**fine, "created_at": True}),
            (wav(), {**fine, "created_at": NOW * 1000}),
        ):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                self.clips.save(audio, metadata, now=NOW)
        self.assertFalse(self.folder.exists())

    def test_an_id_never_leads_out_of_the_folder(self):
        self.save(1)
        (self.root / "secret.wav").write_bytes(wav())
        for clip_id in ("../../secret", "..\\..\\secret", "secret", "", str(self.root / "secret")):
            self.assertIsNone(self.clips.audio_path(clip_id), clip_id)


class RecentClipRouteTests(unittest.TestCase):
    def setUp(self):
        self.service = api_service.Service(self)

    def post(self, body, headers):
        request = urllib.request.Request(self.service.base + "/api/recent-clips", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_a_clip_goes_in_and_comes_back_as_it_was(self):
        metadata = base64.urlsafe_b64encode(json.dumps({"request": REQUEST, "meta": "5.7 s"}).encode()).decode().rstrip("=")
        status, answer = self.post(wav(), {"X-Reference-Metadata": metadata, "Content-Type": "audio/wav"})
        self.assertEqual(status, 201, answer)
        clip = answer["clip"]
        self.assertEqual(self.service.get_json("/api/recent-clips"), {"clips": [clip]})
        status, headers, raw = self.service.request("GET", clip["audio_url"])
        self.assertEqual((status, headers["Content-Type"], raw), (200, "audio/wav", wav()))
        library = Path(self.service.cast.root)
        self.assertTrue((library / "out" / "recent-clips" / f"{clip['id']}.json").is_file(), "with the library it serves")
        status, answer = self.post(wav(), {"Content-Type": "audio/wav"})
        self.assertEqual(status, 400)
        self.assertIn("X-Reference-Metadata", answer["error"])
        self.assertEqual(self.service.request("GET", "/api/recent-clips/001798067540834-0123456789ab/audio")[0], 404)


if __name__ == "__main__":
    unittest.main()
