"""Analyzer + saved resumes tests. Run: python -m unittest discover -s tests -v"""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_foundation import Base  # noqa: E402
from models.models import JobDescription, Resume, ResumeAnalysis  # noqa: E402
from modules.resume_parser import ParseError, extract_name, extract_text, parse_resume  # noqa: E402
from modules.resume_analyzer import analyze_resume  # noqa: E402

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")


def sample(name):
    return os.path.join(SAMPLES, name)


def read(name):
    with open(sample(name), "rb") as fh:
        return fh.read()


def read_text(name):
    with open(sample(name), encoding="utf-8") as fh:
        return fh.read()


class ParserTests(unittest.TestCase):
    def test_pdf_and_docx_extraction(self):
        for fname, ftype in (("sample_resume.pdf", "pdf"), ("sample_resume.docx", "docx")):
            text, pages = extract_text(sample(fname), ftype)
            self.assertIn("alex.morgan@example.com", text)
            self.assertEqual(pages, 1 if ftype == "pdf" else None)
            p = parse_resume(text, pages)
            self.assertEqual(p["name"], "Alex Morgan")
            self.assertEqual(p["email"], "alex.morgan@example.com")
            self.assertIn("98765", p["phone"])
            for sec in ("summary", "experience", "education", "skills", "projects"):
                self.assertIn(sec, p["sections"])

    def test_corrupted_and_wrong_files(self):
        with self.assertRaises(ParseError):
            extract_text(sample("corrupted.pdf"), "pdf")
        with self.assertRaises(ParseError):
            extract_text(sample("sample_resume.pdf"), "docx")

    def test_name_extraction_never_guesses(self):
        self.assertEqual(extract_name("Jane Q. Public\njane@x.io"), ("Jane Q. Public", "high"))
        self.assertEqual(extract_name("jane@x.io\n555 123 4567\nExperience")[0], None)
        self.assertEqual(extract_name("RESUME\nCURRICULUM VITAE")[0], None)


class AnalyzerLogicTests(unittest.TestCase):
    def setUp(self):
        self.text, pages = extract_text(sample("sample_resume.pdf"), "pdf")
        self.parsed = parse_resume(self.text, pages)

    def test_ats_only(self):
        r = analyze_resume(self.text, self.parsed)
        self.assertGreater(r["scores"]["ats"], 50)
        self.assertIsNone(r["scores"]["match"])
        self.assertIn("estimated", r["disclaimer"].lower())
        self.assertEqual(sum(c["max"] for c in r["categories"]), 100)

    def test_job_match(self):
        jd = read_text("sample_job_description.txt")
        r = analyze_resume(self.text, self.parsed, jd, "Backend Developer")
        self.assertIn("Python", r["jd"]["matched"])
        self.assertIn("Flask", r["jd"]["matched"])
        self.assertIn("AWS", r["jd"]["missing"])
        self.assertIn("Kubernetes", r["jd"]["missing"])
        self.assertTrue(0 < r["scores"]["skill_match"] < 100)

    def test_empty_like_resume_scores_low_without_crashing(self):
        text = "just some words without structure " * 5
        p = parse_resume(text, 1)
        r = analyze_resume(text, p)
        self.assertLess(r["scores"]["ats"], 40)


class UploadFlowTests(Base):
    def upload(self, client, fname="sample_resume.pdf", data=None, filename=None, **extra):
        payload = {"resume": (io.BytesIO(data if data is not None else read(fname)), filename or fname),
                   "_csrf": self.token(client, "/analyzer/"), **extra}
        return client.post("/analyzer/analyze", data=payload, content_type="multipart/form-data")

    def student(self, email="s@x.io"):
        self.make_user(email)
        c = self.app.test_client()
        self.login(c, email)
        return c

    def test_job_matcher_entry_point_uses_analyzer_form(self):
        c = self.student()
        response = c.get("/analyzer/matcher")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Match your resume to a job", response.get_data(as_text=True))

    def test_upload_pdf_saves_and_opens_viewer(self):
        c = self.student()
        r = self.upload(c, target_role="Backend Developer",
                        job_description=read_text("sample_job_description.txt"))
        self.assertEqual(r.status_code, 302)
        a = ResumeAnalysis.query.one()
        self.assertEqual(r.headers["Location"], f"/analyzer/{a.id}")
        page = c.get(f"/analyzer/{a.id}").get_data(as_text=True)
        self.assertIn("Alex Morgan", page)
        self.assertIn("Missing skills", page)
        self.assertIn(f"/analyzer/{a.id}/file", page)
        pdf = c.get(f"/analyzer/{a.id}/file")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        dl = c.get(f"/analyzer/{a.id}/download")
        self.assertIn("attachment", dl.headers["Content-Disposition"])
        # stored under a random name inside the user's own folder
        res = Resume.query.one()
        self.assertNotIn("sample", res.stored_filename)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, str(res.user_id), res.stored_filename)))

    def test_upload_docx_preview(self):
        c = self.student()
        self.upload(c, "sample_resume.docx")
        a = ResumeAnalysis.query.one()
        page = c.get(f"/analyzer/{a.id}").get_data(as_text=True)
        self.assertIn(f"/analyzer/{a.id}/preview", page)
        prev = c.get(f"/analyzer/{a.id}/preview?zoom=130")
        self.assertEqual(prev.status_code, 200)
        self.assertIn("ALEX MORGAN", prev.get_data(as_text=True))
        self.assertIn("zoom:130%", prev.get_data(as_text=True))
        self.assertIn("sandbox", prev.headers["Content-Security-Policy"])
        self.assertEqual(c.get(f"/analyzer/{a.id}/file").status_code, 404)  # PDF route is PDF-only

    def test_rejects_bad_uploads_with_friendly_errors(self):
        c = self.student()
        cases = [
            (dict(data=b"hello", filename="notes.txt"), "Only PDF and DOCX"),
            (dict(data=b"", filename="empty.pdf"), "empty"),
            (dict(data=read("corrupted.pdf"), filename="bad.pdf"), "corrupted"),
            (dict(data=b"MZ\x90 not a pdf", filename="evil.pdf"), "a valid PDF or DOCX"),
            (dict(data=read("sample_resume.docx"), filename="renamed.pdf"), "a valid PDF or DOCX"),
        ]
        for kwargs, expected in cases:
            r = self.upload(c, **kwargs)
            self.assertEqual(r.status_code, 400, kwargs["filename"])
            self.assertIn(expected, r.get_data(as_text=True))
        self.assertEqual(Resume.query.count(), 0)
        leftovers = [f for _, _, fs in os.walk(self.tmp.name) for f in fs]
        self.assertEqual(leftovers, [])  # rejected files are not kept on disk

    def test_path_traversal_filename_is_neutralised(self):
        c = self.student()
        r = self.upload(c, data=read("sample_resume.pdf"), filename="../../../etc/passwd.pdf")
        self.assertEqual(r.status_code, 302)
        res = Resume.query.one()
        self.assertNotIn("/", res.original_filename)
        self.assertNotIn("..", res.original_filename)
        self.assertTrue(os.path.realpath(os.path.join(self.tmp.name, str(res.user_id), res.stored_filename))
                        .startswith(os.path.realpath(self.tmp.name)))

    def test_other_users_cannot_see_or_touch_a_saved_resume(self):
        owner = self.student("owner@x.io")
        self.upload(owner)
        a = ResumeAnalysis.query.one()
        other = self.student("other@x.io")
        for path in ("", "/file", "/download", "/preview"):
            self.assertEqual(other.get(f"/analyzer/{a.id}{path}").status_code, 404, path)
        tok = self.token(other, "/analyzer/history")
        self.assertEqual(other.post(f"/analyzer/{a.id}/delete", data={"_csrf": tok}).status_code, 404)
        self.assertEqual(other.post(f"/analyzer/{a.id}/reanalyze", data={"_csrf": tok, "job_description": "x"}).status_code, 404)
        self.assertNotIn("sample resume", other.get("/analyzer/history").get_data(as_text=True).lower())
        self.assertEqual(Resume.query.count(), 1)

    def test_recruiter_and_anonymous_blocked(self):
        self.assertEqual(self.app.test_client().get("/analyzer/history").status_code, 302)
        self.make_user("r@x.io", "recruiter")
        c = self.app.test_client()
        self.login(c, "r@x.io")
        self.assertEqual(c.get("/analyzer/history").status_code, 403)

    def test_history_search_filter_and_delete(self):
        c = self.student()
        self.upload(c, title="Backend CV", target_role="Backend Developer")
        self.upload(c, "sample_resume.docx", title="Design CV", target_role="Designer")
        h = c.get("/analyzer/history").get_data(as_text=True)
        self.assertIn("Backend CV", h)
        self.assertIn("Design CV", h)
        q = c.get("/analyzer/history?q=designer").get_data(as_text=True)
        self.assertIn("Design CV", q)
        self.assertNotIn("Backend CV", q)
        t = c.get("/analyzer/history?type=pdf").get_data(as_text=True)
        self.assertIn("Backend CV", t)
        self.assertNotIn("Design CV", t)
        self.assertIn("No saved resumes match", c.get("/analyzer/history?q=zzzz").get_data(as_text=True))
        a = ResumeAnalysis.query.join(Resume).filter(Resume.title == "Backend CV").one()
        path = os.path.join(self.tmp.name, str(a.user_id), a.resume.stored_filename)
        self.assertTrue(os.path.exists(path))
        r = c.post(f"/analyzer/{a.id}/delete", data={"_csrf": self.token(c, "/analyzer/history")})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(os.path.exists(path))
        self.assertEqual(Resume.query.count(), 1)

    def test_reanalyze_adds_a_second_saved_analysis(self):
        c = self.student()
        self.upload(c)
        first = ResumeAnalysis.query.one()
        tok = self.token(c, f"/analyzer/{first.id}")
        r = c.post(f"/analyzer/{first.id}/reanalyze",
                   data={"_csrf": tok, "target_role": "Data Analyst", "job_description": "Looking for SQL, Tableau and Excel skills."})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ResumeAnalysis.query.count(), 2)
        self.assertEqual(Resume.query.count(), 1)
        self.assertEqual(JobDescription.query.count(), 1)
        newest = ResumeAnalysis.query.order_by(ResumeAnalysis.id.desc()).first()
        self.assertIn("Tableau", newest.result["jd"]["missing"])
        self.assertIn("Analyses of this resume", c.get(f"/analyzer/{newest.id}").get_data(as_text=True))

    def test_dashboard_links_to_saved_resume_and_back_button(self):
        c = self.student()
        self.upload(c, title="My Backend CV")
        a = ResumeAnalysis.query.one()
        dash = c.get("/dashboard").get_data(as_text=True)
        self.assertIn(f'href="/analyzer/{a.id}"', dash)
        self.assertIn("/analyzer/history", dash)
        # every inner page has a real link back to the dashboard
        for path in (f"/analyzer/{a.id}", "/analyzer/history", "/analyzer/", "/profile/"):
            html = c.get(path).get_data(as_text=True)
            self.assertIn('class="btn btn-outline btn-sm back-link" href="/dashboard"', html, path)
        self.assertNotIn("back-link", dash)  # not shown on the dashboard itself


if __name__ == "__main__":
    unittest.main()
