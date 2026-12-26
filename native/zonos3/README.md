# The program that runs ZONOS3-Mini

ZONOS3-Mini speaks through `zonos3-server`, a native program from [Zyphra's repository](https://github.com/Zyphra/ZONOS3-Mini)
(MIT). Zyphra publishes its source and no program for Windows, so Fel's Voice Lab builds one with
`tools/build_zonos3_runtime.py`, from the commit written in `voice_lab/zonos3_runtime.py`, with these two changes:

- **`0001-read-a-ready-wav-without-ffmpeg.patch`** The server hands every voice recording to FFmpeg, even a WAV file that
  is ready to use. The Lab prepares the recording itself, so with this change the server reads such a WAV (44.1 kHz, 16-bit
  or 32-bit float) directly, and nobody needs FFmpeg to clone a voice. Anything else still goes to FFmpeg.
- **`0002-retake-an-ending-left-unread.patch`** The server can follow which word is being read and take a part again when
  words were skipped. Its rule let the end of a line go: "…and walked home alone" sometimes ended before those words, and
  "…looked inside. Empty." before "Empty". With `ZONOS3_LACI_UNREAD_TOKENS=0`, a take that ends before the last piece of
  the text was read is taken again from there. Without that variable the server behaves as Zyphra wrote it. The change also
  adds the reply header `X-Text-Read-Seconds`, the moment the reading reached the end of the text: about one short line in
  six went on after it with the beginning of another word, and the Lab cuts that off (`without_stray_end` in
  `voice_lab/zonos3_runtime.py`).

The archive also holds the licence of everything linked into the program (`licences`) and these files (`changes`). It holds
no model and none of the ready-made voices.
