# Whisper SRT timing audit

A small, read-only Python CLI for checking local SRT subtitle timing before editing or export. Part of AI Model Start.

A subtitle file can be syntactically readable and still have overlapping cues, reversed durations or duplicate cue numbers. An interval may overlap a much longer earlier cue even if its immediate predecessor has already ended. This tool gives you review locations, not an automatic repair.

## Run offline

Requires Python 3.10 or newer; no installation, package dependencies, account, audio, model or network connection needed.

```sh
python3 srt_audit.py examples/clean.srt
python3 srt_audit.py examples/review.srt
python3 -m unittest -v
```

The second file is **fictional**. Its JSON result includes:

| Cue | Finding | Why |
|---|---|---|
| 4 | `nonpositive` | Start and end are both 5,000 ms. |
| 2 | `overlap_witness` with cue 1 | Starts at 1,000 ms; cue 1 ends at 5,000 ms. |
| 3 | `overlap_witness` with cue 1 | The same earlier interval still overlaps cue 3. |

Replace the sample path with a local SRT file you choose. Review the audio and intended subtitle timing before making changes in your preferred editor. The CLI never edits or deletes files, never launches Whisper, and makes no network requests.

## What the result means

- `clean` (exit 0): none of the four checks reported a finding. This is **not** proof the transcript, speaker labels or timing are accurate.
- `review` (exit 1): at least one check found something to review. Overlap can be intentional, for example when speakers talk simultaneously; don't blindly remove it.
- `invalid` (exit 2): the file is unreadable, outside the supported syntax or limits, or has no cues. No partial result is reported.

The report lists cue ordinal (physical order in the input), cue number, source line, start/end in integer milliseconds and, for pair-related findings, a witness cue. It detects zero/reversed duration, repeated cue numbers, decreasing starts relative to the previous cue in file order, and overlap. The overlap check sorts positive intervals by start and ordinal, maintaining a previously seen maximum end; each later interval with a previous overlap gets **one** witness, not every possible pair. Touching endpoints are not overlaps. Nonpositive intervals are excluded from the overlap check. Counts are complete for these definitions; output is capped at 200 finding records, with a count of omitted records.

## Accepted input and limitations

We intentionally support the simple SRT format written by [Whisper's v20250625 SRT writer](https://github.com/openai/whisper/blob/v20250625/whisper/utils.py#L251-L263): positive numeric cue indices, timestamps in `HH:MM:SS,mmm --> HH:MM:SS,mmm` form (2–6 hour digits), at least one text line and blank-line separators; UTF-8 with optional BOM and LF/CRLF. Input is limited to 4 MiB and 20,000 cues. A timing-looking line inside cue text is deliberately rejected as ambiguous.

This is **not** a general SRT parser or media validator. Extended timestamp annotations, alternate encodings and other subtitle formats are out of scope; a malformed intended cue may be indistinguishable from subtitle text without the expected separators. We do not check reading speed, line length, numbering continuity, audio/video length, actual speech alignment, cue text, speaker identity, translation quality, model correctness, or whether an interval should be changed. Use the selected regular file only; do not pass untrusted device paths. Output includes timing and indices but not subtitle text or file paths in the JSON. An external launch environment or shell may record command arguments.

## Scope against existing tools

| Tool | Use it for | This CLI's narrower scope |
|---|---|---|
| [Subtitle Edit](https://github.com/SubtitleEdit/subtitleedit) | Editing and managing subtitles in a dedicated editor. | Non-editing JSON audit for a local file or test pipeline. |
| [pysubs2](https://pysubs2.readthedocs.io/en/latest/) | Python library for reading, editing and converting subtitle formats. | No package dependency; intentionally strict Writer-SRT input and bounded timing findings. |
| [FFmpeg formats](https://ffmpeg.org/ffmpeg-formats.html) | Media and subtitle format handling through demuxers and muxers. | No media processing; read cue times and emit review locations. |

These are complementary tools, not an accuracy or feature benchmark. We did not install or compare their runtime behavior.

If you still need to generate subtitles to audit, see AI Model Start's [local Whisper transcription guide](https://aimodelstart.com/en/guides/transcribe-audio-locally-whisper-turbo/), which provides separate installation and transcription steps. It is not required by this CLI.

## Development

Original code and synthetic examples, MIT. AI assistance was used to prepare this project; the tests are deterministic, not a real speech/model evaluation. No subtitle recordings, downloaded weights, private project files or user data are included.

Test coverage includes nested overlaps, adjacent endpoints, reversed/zero durations, duplicate numbers, decreasing starts, Unicode/BOM and line endings, malformed inputs, bounds, capped reports, an exhaustive small overlap oracle and CLI exit/JSON privacy.
