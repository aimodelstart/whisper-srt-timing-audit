#!/usr/bin/env python3
"""Read-only audit of the SRT shape emitted by Whisper v20250625."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 4 * 1024 * 1024
MAX_CUES = 20000
MAX_FINDINGS = 200
TIME = r"([0-9]{2,6}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})"
TIMING = re.compile(TIME + r" --> " + TIME)
INDEX = re.compile(r"[1-9][0-9]{0,8}")

@dataclass(frozen=True)
class Cue:
    ordinal: int
    number: int
    line: int
    start: int
    end: int

class InputError(ValueError):
    pass

def ms(parts: tuple[str, ...]) -> int:
    h, m, s, fractional = map(int, parts)
    return ((h * 60 + m) * 60 + s) * 1000 + fractional

def parse(raw: bytes) -> list[Cue]:
    if len(raw) > MAX_BYTES:
        raise InputError("input exceeds 4 MiB")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError("input must be UTF-8 (optional BOM)") from None
    content = content.replace("\r\n", "\n")
    if "\r" in content or "\x00" in content:
        raise InputError("unsupported line ending or NUL")
    lines = content.split("\n")
    cues: list[Cue] = []
    pos = 0
    while pos < len(lines):
        if not lines[pos].strip():
            pos += 1
            continue
        line = pos + 1
        if len(cues) >= MAX_CUES:
            raise InputError("too many cues (limit 20000)")
        if not INDEX.fullmatch(lines[pos]):
            raise InputError(f"line {line}: expected positive numeric cue index")
        number = int(lines[pos])
        pos += 1
        if pos >= len(lines) or (match := TIMING.fullmatch(lines[pos])) is None:
            raise InputError(f"line {pos+1}: expected strict SRT timing")
        start, end = ms(match.groups()[:4]), ms(match.groups()[4:])
        pos += 1
        text_start = pos
        while pos < len(lines) and lines[pos].strip():
            # A timing-looking line in a cue is ambiguous: the blank separator may be absent.
            if TIMING.fullmatch(lines[pos]):
                raise InputError(f"line {pos+1}: unexpected timing line in cue text")
            pos += 1
        if pos == text_start:
            raise InputError(f"line {line}: empty cue")
        cues.append(Cue(len(cues)+1, number, line, start, end))
    if not cues:
        raise InputError("no cues")
    return cues

def audit(cues: list[Cue]) -> dict:
    findings: list[dict] = []
    counts = dict(nonpositive=0, duplicate_number=0, out_of_order_start=0, overlap_witness=0)
    def add(kind: str, cue: Cue, other: Cue | None = None) -> None:
        counts[kind] += 1
        if len(findings) < MAX_FINDINGS:
            row = {"kind":kind,"cue":cue.ordinal,"number":cue.number,"line":cue.line,
                   "start_ms":cue.start,"end_ms":cue.end}
            if other is not None:
                row["other_cue"] = other.ordinal
                row["other_number"] = other.number
                row["other_line"] = other.line
            findings.append(row)
    seen: dict[int,Cue] = {}
    previous = None
    for cue in cues:
        if cue.end <= cue.start:
            add("nonpositive", cue)
        if cue.number in seen:
            add("duplicate_number",cue,seen[cue.number])
        else:
            seen[cue.number] = cue
        if previous is not None and cue.start < previous.start:
            add("out_of_order_start",cue,previous)
        previous = cue
    # Sort valid positive intervals. A running maximum end supplies one overlapping
    # witness for every later interval that overlaps any earlier interval.
    # Adjacent endpoints do not overlap. This is NOT an exhaustive pair count.
    longest: Cue | None = None
    for cue in sorted((c for c in cues if c.end > c.start),key=lambda c:(c.start,c.ordinal)):
        if longest is not None and cue.start < longest.end:
            add("overlap_witness",cue,longest)
        if longest is None or cue.end > longest.end:
            longest = cue
    return {"status":"review" if any(counts.values()) else "clean",
            "cue_count":len(cues),"counts":counts,"findings":findings,
            "findings_omitted":sum(counts.values())-len(findings)}

def read_file(path: Path) -> bytes:
    # No recursion, writes, network, or automatic media reads.
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise InputError("input must be a regular file")
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise InputError("input must be a regular file")
            with os.fdopen(fd, "rb", closefd=False) as handle:
                return handle.read(MAX_BYTES + 1)
        finally:
            os.close(fd)
    except OSError:
        raise InputError("could not read selected file") from None

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path,help="local UTF-8 Whisper-style .srt")
    args=parser.parse_args(argv)
    try:
        result=audit(parse(read_file(args.file)))
    except InputError as exc:
        print(json.dumps({"status":"invalid","error":str(exc)},ensure_ascii=True))
        return 2
    print(json.dumps(result,indent=2,ensure_ascii=True))
    return int(result["status"]=="review")

if __name__ == "__main__":
    sys.exit(main())
