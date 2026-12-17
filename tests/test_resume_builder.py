"""Resume Builder routes and ownership tests."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_foundation import Base
from models.models import Resume, ResumeVersion, db


class ResumeBuilderTests(Base):
    def student_client(self, email="builder@example.com"):
        self.make_user(email)
        c = self.app.test_client()
        self.login(c, email)
        return c

    def test_gallery_filters_and_template_preview(self):
        c = self.student_client()
        page = c.get("/resume-builder/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Modern Professional", page.get_data(as_text=True))
        filtered = c.get("/resume-builder/?industry=Technology")
        self.assertIn("Technical Specialist", filtered.get_data(as_text=True))
        self.assertNotIn("Healthcare Professional", filtered.get_data(as_text=True))
        self.assertEqual(c.get("/resume-builder/template/modern").status_code, 200)
        self.assertEqual(c.get("/resume-builder/template/not-a-template").status_code, 404)

    def test_create_save_edit_and_preview_resume(self):
        c = self.student_client()
        token = self.token(c, "/resume-builder/")
        payload = {
            "_csrf": token, "name": "Asha Rao", "email": "asha@example.com",
            "headline": "Python Developer", "title": "Asha Resume", "template": "technical",
            "summary": "Python developer building useful applications.",
            "skills": "Python, Flask, SQL",
            "education": "B.Tech — University — 2026",
            "experiences_json": json.dumps([{"role": "Intern", "company": "Acme", "dates": "2025", "details": "Built an internal tool."}]),
            "projects_json": "[]",
        }
        created = c.post("/resume-builder/save", data=payload)
        self.assertEqual(created.status_code, 302)
        resume = Resume.query.one()
        self.assertEqual(resume.parsed_data["skills"], ["Python", "Flask", "SQL"])
        self.assertEqual(ResumeVersion.query.filter_by(resume_id=resume.id).count(), 1)
        preview = c.get(f"/resume-builder/{resume.id}")
        self.assertEqual(preview.status_code, 200)
        self.assertIn("Asha Rao", preview.get_data(as_text=True))
        edit_token = self.token(c, f"/resume-builder/{resume.id}/edit")
        payload.update({"_csrf": edit_token, "summary": "Updated summary"})
        saved = c.post(f"/resume-builder/{resume.id}/edit", data=payload)
        self.assertEqual(saved.status_code, 302)
        db.session.refresh(resume)
        self.assertEqual(resume.parsed_data["summary"], "Updated summary")
        self.assertEqual(ResumeVersion.query.filter_by(resume_id=resume.id).count(), 2)

    def test_resume_save_requires_valid_email(self):
        c = self.student_client()
        token = self.token(c, "/resume-builder/")
        response = c.post("/resume-builder/save", data={
            "_csrf": token, "name": "Asha Rao", "email": "not-an-email",
            "experiences_json": "[]", "projects_json": "[]",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Resume.query.count(), 0)
        self.assertIn("valid email", response.get_data(as_text=True).lower())

    def test_import_pdf_creates_editable_resume(self):
        from io import BytesIO
        from pathlib import Path
        c = self.student_client()
        sample = Path(__file__).parent / "sample_data" / "sample_resume.pdf"
        token = self.token(c, "/resume-builder/import")
        with sample.open("rb") as handle:
            response = c.post("/resume-builder/import", data={
                "_csrf": token,
                "resume_file": (BytesIO(handle.read()), "sample_resume.pdf"),
            }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        resume = Resume.query.one()
        self.assertEqual(resume.source, "built")
        self.assertEqual(resume.parsed_data["email"], "alex.morgan@example.com")
        self.assertEqual(c.get(f"/resume-builder/{resume.id}/edit").status_code, 200)

    def test_import_docx_and_rejects_mismatched_file(self):
        from io import BytesIO
        from pathlib import Path
        c = self.student_client()
        token = self.token(c, "/resume-builder/import")
        sample = Path(__file__).parent / "sample_data" / "sample_resume.docx"
        with sample.open("rb") as handle:
            response = c.post("/resume-builder/import", data={
                "_csrf": token,
                "resume_file": (BytesIO(handle.read()), "sample_resume.docx"),
            }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        resume = Resume.query.one()
        self.assertEqual(resume.parsed_data["email"], "alex.morgan@example.com")

        token = self.token(c, "/resume-builder/import")
        rejected = c.post("/resume-builder/import", data={
            "_csrf": token,
            "resume_file": (BytesIO(b"not a real pdf"), "fake.pdf"),
        }, content_type="multipart/form-data")
        self.assertEqual(rejected.status_code, 302)
        self.assertEqual(Resume.query.count(), 1)

    def test_resume_is_private_and_exports_are_downloads(self):
        owner = self.student_client("owner@example.com")
        token = self.token(owner, "/resume-builder/")
        owner.post("/resume-builder/save", data={"_csrf": token, "name": "Owner", "email": "owner@example.com",
                    "title": "Private CV", "template": "modern", "experiences_json": "[]", "projects_json": "[]"})
        resume = Resume.query.one()
        other = self.student_client("other@example.com")
        self.assertEqual(other.get(f"/resume-builder/{resume.id}").status_code, 404)
        self.assertEqual(other.get(f"/resume-builder/{resume.id}/download/pdf").status_code, 404)
        pdf = owner.get(f"/resume-builder/{resume.id}/download/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        word = owner.get(f"/resume-builder/{resume.id}/download/docx")
        self.assertEqual(word.status_code, 200)
        self.assertEqual(word.data[:2], b"PK")
