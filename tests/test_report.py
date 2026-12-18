"""Evidence report: escaping, disclosure, privacy and download."""
from pathlib import Path
import sys
import unittest

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import app, runs
from backend.report import render_report

EVIL = "<script>alert(1)</script>\"'&"


def sample(asset="rack", family="rack", status="supported"):
    return dict(version="1.0", commitment="a"*64, recordings={"on_0_m1": "b"*64}, events=[],
                plan=dict(asset=asset, family=family, sr=32000, id="fan3", mic="m1", control="fan1", method="envelope"),
                verdict=dict(status=status, subject="Fan 3", detail="3/3 pairs passed.", metric="Prominence",
                             prediction="Expect a drop.", columns=["Pair", "Running"], rows=[["1", 15.2]]))


class Report(unittest.TestCase):
    def test_content(self):
        page = render_report(sample())
        for part in ("Supported", "Fan 3", "15.2", "a"*64, "b"*64, "Human review", "Limits of this claim"):
            self.assertIn(part, page)

    def test_dynamic_fields_are_escaped(self):
        cert = sample(status=EVIL)
        cert.update(version=EVIL, commitment=EVIL, recordings={EVIL: EVIL})
        cert["plan"] = {k: EVIL for k in cert["plan"]}
        cert["plan"]["band"] = [EVIL, EVIL]
        cert["verdict"].update({k: EVIL for k in ("subject", "detail", "metric", "prediction", "threshold")},
                               columns=[EVIL], rows=[[EVIL]], survey=[[EVIL]])
        page = render_report(cert)
        self.assertNotIn("<script", page)
        self.assertNotIn(EVIL, page)
        self.assertIn("&lt;script&gt;", page)

    def test_audio_origin(self):
        for asset, family, words in (("rack", "rack", "Simulated audio"), ("plant", "rack", "Simulated audio"),
                                     ("rail", "rail", "Simulated audio"), ("pump", "field", "Real audio"),
                                     ("custom", "field", "User-supplied audio"), ("other", "x", "origin not recorded")):
            with self.subTest(asset):
                self.assertIn(words, render_report(sample(asset, family)))

    def test_private_fields_are_omitted(self):
        cert = sample()
        cert.update(truth="SECRET", events=[dict(detail="SECRET")])
        cert["plan"].update(note="SECRET", spec=dict(name="SECRET"))
        cert["verdict"]["truth"] = "SECRET"
        self.assertNotIn("SECRET", render_report(cert))

    def test_malformed_receipts_do_not_claim_success(self):
        for cert in ({}, None, dict(plan=[], verdict="x", recordings=None)):
            self.assertIn("Result unavailable", render_report(cert))

    def test_unusual_characters_encode(self):
        cert = sample()
        cert["verdict"]["subject"] = "a\u202eb\ud800c"
        page = render_report(cert)
        page.encode("utf-8")
        self.assertNotIn("\u202e", page)

    def test_download(self):
        runs["report"] = dict(status="done", cert=sample(), truth=dict(kind="HIDDEN", id="HIDDEN"))
        self.addCleanup(runs.pop, "report", None)
        client = TestClient(app, base_url="http://localhost")
        response = client.get("/api/runs/report/report")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertNotIn("HIDDEN", response.text)
        runs["report"]["status"] = "running"
        self.assertEqual(client.get("/api/runs/report/report").status_code, 409)
        self.assertEqual(client.get("/api/runs/missing/report").status_code, 404)


if __name__ == "__main__":
    unittest.main()
