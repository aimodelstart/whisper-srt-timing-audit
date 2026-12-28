import json
import itertools
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from srt_audit import Cue, InputError, MAX_BYTES, MAX_CUES, MAX_FINDINGS, audit, parse

ROOT=Path(__file__).resolve().parent
def srt(*rows):
    return ("\n\n".join(f"{i}\n{a} --> {b}\nSynthetic test" for i,a,b in rows)+"\n").encode()
Z="00:00:00,000"; A="00:00:01,000"; B="00:00:02,000"; C="00:00:03,000"

class AuditTests(unittest.TestCase):
    def test_clean_and_adjacent(self):
        r=audit(parse(srt((1,Z,A),(2,A,B))))
        self.assertEqual(r["status"],"clean")
        self.assertEqual(sum(r["counts"].values()),0)
    def test_overlap_nested_not_just_previous(self):
        r=audit(parse((ROOT/"examples/review.srt").read_bytes()))
        self.assertEqual(r["counts"]["overlap_witness"],2)
        self.assertEqual([(x["cue"],x["other_cue"]) for x in r["findings"] if x["kind"]=="overlap_witness"],[(2,1),(3,1)])
        self.assertEqual(r["counts"]["nonpositive"],1)
    def test_out_of_order_and_duplicate(self):
        r=audit(parse(srt((7,B,C),(7,Z,A))))
        self.assertEqual(r["counts"]["duplicate_number"],1)
        self.assertEqual(r["counts"]["out_of_order_start"],1)
        self.assertEqual(r["counts"]["overlap_witness"],0)
    def test_reversed_invalid_interval_not_overlap(self):
        r=audit(parse(srt((1,B,A),(2,Z,C))))
        self.assertEqual(r["counts"]["nonpositive"],1)
        self.assertEqual(r["counts"]["overlap_witness"],0)
    def test_equal_starts(self):
        r=audit(parse(srt((1,Z,A),(2,Z,B))))
        self.assertEqual(r["counts"]["overlap_witness"],1)
        self.assertEqual(r["counts"]["out_of_order_start"],0)
    def test_bom_crlf_and_unicode(self):
        raw=b"\xef\xbb\xbf"+srt((1,Z,A)).replace(b"\n",b"\r\n").replace(b"Synthetic test","日本語".encode())
        self.assertEqual(len(parse(raw)),1)
    def test_long_hours(self):
        self.assertEqual(parse(srt((1,"100:00:00,000","100:00:01,000")))[0].start,360000000)
    def test_bad_timing(self):
        for bad in ("1:00:00,000","00:60:00,000","00:00:60,000","00:00:00.000","00:00:00,00","00:00:00,000 X"):
            with self.subTest(bad=bad),self.assertRaises(InputError): parse(srt((1,bad,A)))
    def test_invalid_structure(self):
        for raw in (b"",b"\xff",b"1\n",b"0\n"+srt((1,Z,A)),srt((1,Z,A)).replace(b"Synthetic test",b""),srt((1,Z,A)).replace(b"Synthetic test",b"a\x00b"),srt((1,Z,A)).replace(b"\n",b"\r"),srt((1,Z,A),(2,A,B)).replace(b"\n\n",b"\n")):
            with self.subTest(raw=raw),self.assertRaises(InputError): parse(raw)
    def test_bounds(self):
        with self.assertRaises(InputError): parse(b"x"*(MAX_BYTES+1))
        with self.assertRaises(InputError): parse(((srt((1,Z,A))+b"\n")*(MAX_CUES+1)))
    def test_finding_cap_preserves_totals(self):
        cues=[Cue(i,i,i,0,2000) for i in range(1,MAX_FINDINGS+10)]
        r=audit(cues)
        self.assertEqual(r["counts"]["overlap_witness"],len(cues)-1)
        self.assertEqual(len(r["findings"]),MAX_FINDINGS)
        self.assertEqual(r["findings_omitted"],len(cues)-1-MAX_FINDINGS)
    def test_exhaustive_overlap_witness_oracle(self):
        intervals=list(itertools.combinations(range(4),2))
        for items in itertools.product(intervals,repeat=3):
            cues=[Cue(i+1,i+1,i+1,a,b) for i,(a,b) in enumerate(items)]
            ordered=sorted(cues,key=lambda c:(c.start,c.ordinal))
            expected={c.ordinal for i,c in enumerate(ordered) if any(p.end>c.start for p in ordered[:i])}
            r=audit(cues)
            actual={x["cue"] for x in r["findings"] if x["kind"]=="overlap_witness"}
            self.assertEqual(actual,expected)
    def test_cli_exit_and_privacy(self):
        for filename,code in (("clean.srt",0),("review.srt",1)):
            proc=subprocess.run([sys.executable,str(ROOT/"srt_audit.py"),str(ROOT/"examples"/filename)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,code)
            self.assertNotIn("Fictional narration",proc.stdout)
            self.assertFalse(proc.stderr)
            json.loads(proc.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bad.srt"; p.write_bytes(b"PRIVATE TEXT MALFORMED")
            proc=subprocess.run([sys.executable,str(ROOT/"srt_audit.py"),str(p)],capture_output=True,text=True)
            self.assertEqual(proc.returncode,2)
            self.assertNotIn("PRIVATE TEXT",proc.stdout)
            self.assertNotIn(tmp,proc.stdout)
            self.assertEqual(json.loads(proc.stdout)["status"],"invalid")
            proc=subprocess.run([sys.executable,str(ROOT/"srt_audit.py"),tmp],capture_output=True,text=True)
            self.assertEqual(proc.returncode,2)
if __name__=="__main__": unittest.main()
