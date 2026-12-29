"""The pages: the studio (serve.html) and the comparison page (compare.html) with the person's saved choices written into
them (ui_preferences.py), the scripts they load, the files under out/ that they play, and Model studio's recent clips
(recent_clips.py), and the recorded samples of the ready-made voices (voice_samples.py)."""

from app_version import REPOSITORY
from voice_lab import voice_samples
from voice_lab.recent_clips import MAX_CLIP_BYTES, RecentClips

DISCUSSIONS_URL = f"https://github.com/{REPOSITORY}/discussions"


def register(router, lab):
    """The Pages rows of api_spec.ROUTES, the page's saved choices (/api/preferences) and its recent clips."""
    serve, preferences = lab.serve, lab.preferences
    recent = RecentClips(lab.library_root)

    @router.get("/", "/index.html")
    def main_page(self, parsed, req):
        self._send(
            200, preferences.render(serve.PAGE.replace("__DISCUSSIONS_URL__", DISCUSSIONS_URL)), "text/html; charset=utf-8"
        )

    @router.get("/compare", "/compare.html")
    def compare_page(self, parsed, req):
        self._send(200, preferences.render(serve.COMPARE_PAGE), "text/html; charset=utf-8")

    @router.get(
        "/theme.js",
        "/voice_workflows.js",
        "/voice_library.js",
        "/drama3-studio.js",
        *(f"/{name}" for name in sorted(serve.PAGE_SCRIPTS)),
    )
    def page_script(self, parsed, req):
        name = "drama3_studio.js" if parsed.path == "/drama3-studio.js" else parsed.path.lstrip("/")
        self._send(200, (serve.WEB / name).read_bytes(), "text/javascript; charset=utf-8")

    @router.get("/api/voice-samples")
    def samples(self, parsed, req):
        self._json(200, voice_samples.public())

    @router.get("/voices/{sample_file}.mp3")
    def sample_audio(self, parsed, req, sample_file):
        path = voice_samples.path_of(f"{sample_file}.mp3")
        if path is None:
            return self._json(404, {"error": "There is no such voice sample."})
        self._send_path(path, "audio/mpeg")

    @router.get("/out/*")
    def out_file(self, parsed, req, rest):
        """Files the Lab wrote to its out folder, such as a converted voice."""
        parts = rest.split("/")
        # Plain names only. An empty or ".." part, a drive or a backslash could name something outside out/, and
        # //server/share/x.wav would have Windows contact that server before the check below could refuse it.
        if any(part in ("", ".", "..") or "\\" in part or ":" in part for part in parts):
            return self._json(404, {"error": "not found"})
        target = serve.OUT.joinpath(*parts).resolve()
        ctype = {".wav": "audio/wav", ".json": "application/json"}.get(target.suffix)
        if ctype and serve.OUT.resolve() in target.parents and target.is_file():
            self._send(200, target.read_bytes(), ctype)
        else:
            self._json(404, {"error": "not found"})

    @router.get("/api/preferences")
    def get_preferences(self, parsed, req):
        self._json(200, preferences.get())

    @router.post("/api/preferences")
    def save_preferences(self, parsed, req):
        try:
            self._json(200, preferences.save(req))
        except OSError:
            self._json(500, {"error": "Could not save appearance preferences."})

    @router.get("/api/recent-clips")
    def recent_clips(self, parsed, req):
        self._json(200, {"clips": recent.list()})

    @router.post("/api/recent-clips")
    def keep_recent_clip(self, parsed, req):
        body = self._read_body(MAX_CLIP_BYTES)
        try:
            metadata = self._reference_metadata()
        except ValueError as exc:
            raise ValueError("Send the clip's request and meta as base64url JSON in the X-Reference-Metadata header.") from exc
        self._json(201, {"clip": recent.save(body, metadata)})

    @router.get("/api/recent-clips/{clip_id}/audio")
    def recent_clip_audio(self, parsed, req, clip_id):
        path = recent.audio_path(clip_id)
        if path is None:
            return self._json(404, {"error": "not found"})
        self._send(200, path.read_bytes(), "audio/wav")
