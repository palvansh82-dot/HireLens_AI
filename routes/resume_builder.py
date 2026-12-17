"""Template gallery and saved resume builder."""
import io
import json
import os
import re
from datetime import datetime

from flask import Blueprint, abort, current_app, flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from models.models import Resume, ResumeVersion, db

bp = Blueprint("resume_builder", __name__, url_prefix="/resume-builder")

# Original HireLens templates. Names and descriptions are inspired by common resume conventions;
# layouts are implemented here rather than copied from third-party proprietary templates.
TEMPLATES = [
    dict(id="modern", name="Modern Professional", category="Modern", level="All levels", industry="All industries", color="#2F5CF8", layout="single", popular=True, description="Clean hierarchy, crisp headings and balanced whitespace."),
    dict(id="classic", name="Classic Executive", category="Classic", level="Experienced", industry="Business", color="#26364F", layout="single", popular=True, description="Traditional structure for established professionals."),
    dict(id="minimal", name="Minimal ATS", category="Minimal", level="Entry level", industry="All industries", color="#111827", layout="single", popular=True, description="Simple, highly readable and ATS-conscious."),
    dict(id="creative", name="Creative Studio", category="Creative", level="All levels", industry="Design", color="#7C3AED", layout="two", popular=False, description="Expressive accent styling for creative portfolios."),
    dict(id="technical", name="Technical Specialist", category="Modern", level="All levels", industry="Technology", color="#0F766E", layout="single", popular=True, description="Skills-forward structure for technical roles."),
    dict(id="student", name="Graduate Starter", category="Minimal", level="Student", industry="Education", color="#2F5CF8", layout="single", popular=False, description="Education and projects take priority."),
    dict(id="compact", name="Compact One Page", category="Minimal", level="Entry level", industry="All industries", color="#475569", layout="single", popular=False, description="Space-efficient layout for concise experience."),
    dict(id="elegant", name="Elegant Sidebar", category="Creative", level="Experienced", industry="Business", color="#9A6B45", layout="two", popular=False, description="Distinctive sidebar with refined typography."),
    dict(id="analyst", name="Data & Analytics", category="Modern", level="All levels", industry="Technology", color="#2563EB", layout="single", popular=False, description="Highlights tools, projects and measurable outcomes."),
    dict(id="healthcare", name="Healthcare Professional", category="Classic", level="All levels", industry="Healthcare", color="#0E7490", layout="single", popular=False, description="Clear credentials, clinical experience and certifications."),
    dict(id="career-change", name="Career Changer", category="Modern", level="Experienced", industry="All industries", color="#6D5BD0", layout="single", popular=False, description="Transferable skills and relevant achievements up front."),
    dict(id="bold", name="Bold Contemporary", category="Creative", level="All levels", industry="Marketing", color="#D97706", layout="two", popular=False, description="Confident visual style for communications and marketing."),
]

def _template(template_id):
    return next((t for t in TEMPLATES if t["id"] == template_id), TEMPLATES[0])

def _lines(value):
    return [x.strip() for x in (value or "").splitlines() if x.strip()]

def _clean(value, limit=3000):
    return (value or "").strip()[:limit]

def _resume_data(form):
    experiences = []
    # Repeatable experience rows are sent as JSON by the editor.
    try:
        raw = json.loads(form.get("experiences_json", "[]"))
        if isinstance(raw, list):
            for item in raw[:12]:
                if isinstance(item, dict):
                    row = {k: _clean(str(item.get(k) or ""), 1200) for k in ("role", "company", "location", "dates", "details")}
                    if row["role"] or row["company"] or row["details"]:
                        experiences.append(row)
    except (ValueError, TypeError):
        pass
    projects = []
    try:
        raw = json.loads(form.get("projects_json", "[]"))
        if isinstance(raw, list):
            for item in raw[:12]:
                if isinstance(item, dict):
                    row = {k: _clean(str(item.get(k) or ""), 1000) for k in ("name", "link", "details")}
                    if any(row.values()):
                        projects.append(row)
    except (ValueError, TypeError):
        pass
    return {
        "name": _clean(form.get("name"), 120), "headline": _clean(form.get("headline"), 180),
        "email": _clean(form.get("email"), 180), "phone": _clean(form.get("phone"), 60),
        "location": _clean(form.get("location"), 180), "website": _clean(form.get("website"), 240),
        "summary": _clean(form.get("summary"), 3000),
        "skills": [x.strip() for x in re.split(r"[,;]+", form.get("skills") or "") if x.strip()][:40], "experiences": experiences,
        "education": _lines(form.get("education"))[:20], "projects": projects,
        "certifications": _lines(form.get("certifications"))[:20],
    }

def _valid_email(value):
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", value or ""))


def _owned_resume(resume_id):
    resume = db.session.get(Resume, resume_id)
    if not resume or resume.user_id != current_user.id or resume.source != "built":
        abort(404)
    return resume

@bp.get("/")
@login_required
def index():
    if current_user.role != "student":
        abort(403)
    q = _clean(request.args.get("q"), 80).lower()
    category = request.args.get("category", "All")
    level = request.args.get("level", "All")
    industry = request.args.get("industry", "All")
    layout = request.args.get("layout", "All")
    templates = [t for t in TEMPLATES if
        (not q or q in (t["name"] + " " + t["description"] + " " + t["industry"]).lower()) and
        (category == "All" or t["category"] == category) and
        (level == "All" or t["level"] in (level, "All levels")) and
        (industry in ("All", "All industries") or t["industry"] in (industry, "All industries")) and
        (layout == "All" or t["layout"] == layout)]
    resumes = Resume.query.filter_by(user_id=current_user.id, source="built").order_by(Resume.updated_at.desc()).limit(8).all()
    return render_template("resume_templates.html", templates=templates, all_templates=TEMPLATES,
                           resumes=resumes, filters=dict(q=q, category=category, level=level, industry=industry, layout=layout))

@bp.route("/import", methods=["GET", "POST"])
@login_required
def import_resume():
    if current_user.role != "student":
        abort(403)
    if request.method == "GET":
        return render_template("resume_import.html")
    upload = request.files.get("resume_file")
    if not upload or not upload.filename:
        flash("Choose a PDF or DOCX resume to import.", "error")
        return redirect(url_for("resume_builder.import_resume"))
    from werkzeug.utils import secure_filename
    safe_name = secure_filename(upload.filename)
    ext = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
    if not safe_name or ext not in ("pdf", "docx"):
        flash("Only PDF and DOCX files are supported.", "error")
        return redirect(url_for("resume_builder.import_resume"))
    import tempfile
    from modules.resume_parser import ParseError, extract_text, parse_resume, sniff_type
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix="." + ext, delete=False) as tmp:
            temp_path = tmp.name
            upload.save(tmp)
        if os.path.getsize(temp_path) == 0:
            raise ParseError("That file is empty. Choose a different resume file.")
        with open(temp_path, "rb") as handle:
            actual_type = sniff_type(handle.read(8), temp_path)
        if actual_type != ext:
            raise ParseError("The file contents do not match its extension. Upload a valid PDF or DOCX.")
        text, pages = extract_text(temp_path, ext)
        if len(text.strip()) < 30:
            raise ParseError("We could not extract enough readable text. Try a text-based PDF or DOCX file.")
        parsed = parse_resume(text, pages)
    except ParseError as exc:
        flash(str(exc), "error")
        return redirect(url_for("resume_builder.import_resume"))
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
    sections = parsed.get("section_text", {})
    data = {"name": parsed.get("name") or current_user.name, "headline": "", "email": parsed.get("email") or current_user.email,
            "phone": parsed.get("phone") or "", "location": "", "website": ", ".join(parsed.get("links") or []),
            "summary": sections.get("summary", ""), "skills": parsed.get("listed_skills") or [],
            "experiences": ([{"role": "", "company": "", "location": "", "dates": "", "details": sections.get("experience", "")}] if sections.get("experience") else []),
            "education": ([sections["education"]] if sections.get("education") else []),
            "projects": ([{"name": "", "link": "", "details": sections.get("projects", "")}] if sections.get("projects") else []),
            "certifications": ([sections["certifications"]] if sections.get("certifications") else [])}
    resume = Resume(user_id=current_user.id, title=_clean(upload.filename.rsplit(".", 1)[0], 200) or "Imported resume",
                    source="built", parsed_data=data, extracted_text=text, template="modern")
    db.session.add(resume)
    db.session.flush()
    db.session.add(ResumeVersion(resume_id=resume.id, version_number=1, data=data, template="modern", note="Imported resume"))
    db.session.commit()
    flash("Resume imported. Review the extracted fields and correct anything that needs attention.", "success")
    return redirect(url_for("resume_builder.edit", resume_id=resume.id))


@bp.get("/template/<template_id>")
@login_required
def template_preview(template_id):
    if current_user.role != "student":
        abort(403)
    template = _template(template_id)
    if template["id"] != template_id:
        abort(404)
    sample = {"name": current_user.name, "headline": "Your professional headline", "email": current_user.email,
              "phone": "+91 98765 43210", "location": "City, Country", "website": "linkedin.com/in/yourname",
              "summary": "A concise professional summary that highlights your strengths, relevant experience and career direction.",
              "experiences": [{"role": "Your latest role", "company": "Company name", "location": "City", "dates": "2024 – Present",
                               "details": "Describe a meaningful contribution, the tools you used and the outcome. Keep every claim accurate."}],
              "skills": ["Python", "Communication", "Problem solving", "Project management"],
              "education": ["Degree or qualification — Institution — Graduation year"],
              "projects": [{"name": "Featured project", "link": "portfolio.example", "details": "Briefly explain what you built and why it matters."}],
              "certifications": ["Relevant certification"]}
    return render_template("template_preview.html", template=template, data=sample)


@bp.get("/new")
@login_required
def new():
    if current_user.role != "student":
        abort(403)
    template = _template(request.args.get("template", "modern"))
    data = {"name": current_user.name, "email": current_user.email, "headline": "", "phone": "", "location": "",
            "website": "", "summary": "", "skills": [], "experiences": [], "education": [], "projects": [], "certifications": []}
    return render_template("resume_editor.html", resume=None, data=data, template=template, templates=TEMPLATES)

@bp.route("/<int:resume_id>/edit", methods=["GET", "POST"])
@login_required
def edit(resume_id):
    if current_user.role != "student":
        abort(403)
    resume = _owned_resume(resume_id)
    if request.method == "POST":
        data = _resume_data(request.form)
        template = _template(request.form.get("template", resume.template))
        title = _clean(request.form.get("title"), 200) or "My resume"
        if not data["name"] or not _valid_email(data["email"]):
            flash("Please add your name and a valid email address.", "error")
            return render_template("resume_editor.html", resume=resume, data=data, template=template, templates=TEMPLATES), 400
        resume.title, resume.parsed_data, resume.template = title, data, template["id"]
        resume.extracted_text = _to_text(data)
        version = (max([v.version_number for v in resume.versions], default=0) + 1)
        db.session.add(ResumeVersion(resume=resume, version_number=version, data=data, template=template["id"], note="Saved from editor"))
        db.session.commit()
        flash("Your resume has been saved.", "success")
        return redirect(url_for("resume_builder.preview", resume_id=resume.id))
    return render_template("resume_editor.html", resume=resume, data=resume.parsed_data or {}, template=_template(resume.template), templates=TEMPLATES)

@bp.post("/save")
@login_required
def save():
    if current_user.role != "student":
        abort(403)
    data = _resume_data(request.form)
    template = _template(request.form.get("template", "modern"))
    title = _clean(request.form.get("title"), 200) or (data["name"] + " Resume" if data["name"] else "My resume")
    if not data["name"] or not _valid_email(data["email"]):
        flash("Please add your name and a valid email address before saving.", "error")
        return render_template("resume_editor.html", resume=None, data=data, template=template, templates=TEMPLATES), 400
    resume = Resume(user_id=current_user.id, title=title, source="built", parsed_data=data,
                    extracted_text=_to_text(data), template=template["id"])
    db.session.add(resume)
    db.session.flush()
    db.session.add(ResumeVersion(resume_id=resume.id, version_number=1, data=data, template=template["id"], note="Created"))
    db.session.commit()
    flash("Your resume has been created.", "success")
    return redirect(url_for("resume_builder.preview", resume_id=resume.id))

@bp.get("/<int:resume_id>")
@login_required
def preview(resume_id):
    resume = _owned_resume(resume_id)
    return render_template("resume_preview.html", resume=resume, data=resume.parsed_data or {},
                           template=_template(resume.template), templates=TEMPLATES)

@bp.post("/<int:resume_id>/delete")
@login_required
def delete(resume_id):
    resume = _owned_resume(resume_id)
    db.session.delete(resume)
    db.session.commit()
    flash("Resume deleted.", "success")
    return redirect(url_for("resume_builder.index"))

@bp.get("/<int:resume_id>/download/<fmt>")
@login_required
def download(resume_id, fmt):
    resume = _owned_resume(resume_id)
    data = resume.parsed_data or {}
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", resume.title).strip("-")[:60] or "resume"
    if fmt == "pdf":
        return _pdf_response(data, _template(resume.template), safe)
    if fmt == "docx":
        return _docx_response(data, _template(resume.template), safe)
    abort(404)

@bp.post("/ai/suggest")
@login_required
def ai_suggest():
    if current_user.role != "student":
        abort(403)
    payload = request.get_json(silent=True) or {}
    text = _clean(str(payload.get("text", "")), 2500)
    kind = payload.get("kind", "summary")
    if not text:
        return {"error": "Enter some source text first."}, 400
    api_key = current_app.config.get("GEMINI_API_KEY")
    if not api_key:
        return {"error": "Gemini is not configured. Add GEMINI_API_KEY to your .env file."}, 503
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        prompt = ("Improve the following resume " + ("professional summary" if kind == "summary" else "achievement bullet points") +
                  ". Preserve all facts, employers, dates, skills and numbers. Do not invent metrics or experience. Return only the improved text.\n\n" + text)
        response = client.models.generate_content(model=current_app.config.get("GEMINI_MODEL") or "gemini-3.5-flash-lite", contents=prompt)
        result = (response.text or "").strip()
        if not result:
            return {"error": "The AI returned an empty suggestion. Try again."}, 502
        return {"suggestion": result}
    except Exception:
        current_app.logger.exception("Gemini resume suggestion failed")
        return {"error": "AI suggestion failed. Check your Gemini model, API key and connection."}, 502

def _to_text(d):
    parts = [d.get("name", ""), d.get("headline", ""), d.get("email", ""), d.get("phone", ""), d.get("location", ""),
             d.get("summary", ""), "Skills: " + ", ".join(d.get("skills", []))]
    for e in d.get("experiences", []):
        parts += [e.get("role", ""), e.get("company", ""), e.get("dates", ""), e.get("details", "")]
    parts += d.get("education", [])
    for p in d.get("projects", []):
        parts += [p.get("name", ""), p.get("details", "")]
    parts += d.get("certifications", [])
    return "\n".join(x for x in parts if x)

def _pdf_response(data, template, filename):
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable, KeepTogether
    except ImportError:
        flash("PDF export requires reportlab. Install the project requirements.", "error")
        return redirect(url_for("resume_builder.index"))
    buff = io.BytesIO()
    doc = SimpleDocTemplate(buff, pagesize=A4, rightMargin=17*mm, leftMargin=17*mm, topMargin=16*mm, bottomMargin=16*mm)
    accent = colors.HexColor(template["color"])
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="NameX", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=23, leading=27, textColor=accent, alignment=TA_LEFT, spaceAfter=3))
    styles.add(ParagraphStyle(name="SectionX", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=accent, spaceBefore=12, spaceAfter=4))
    styles.add(ParagraphStyle(name="BodyX", parent=styles["BodyText"], fontName="Helvetica", fontSize=9, leading=12, spaceAfter=3))
    from xml.sax.saxutils import escape
    story = [Paragraph(escape(data.get("name") or "Your Name"), styles["NameX"])]
    contact = " · ".join(x for x in [data.get("headline"), data.get("email"), data.get("phone"), data.get("location"), data.get("website")] if x)
    if contact: story += [Paragraph(escape(contact), styles["BodyX"]), Spacer(1, 5)]
    def section(title, items):
        if not items: return
        story.extend([Paragraph(escape(title.upper()), styles["SectionX"]), HRFlowable(width="100%", thickness=.6, color=accent, spaceAfter=5)])
        for item in items:
            story.append(Paragraph(escape(str(item)).replace("\n", "<br/>"), styles["BodyX"]))
    section("Professional summary", [data.get("summary", "")])
    section("Experience", [f'{e.get("role","")} | {e.get("company","")} | {e.get("dates","")}\n{e.get("details","")}' for e in data.get("experiences", [])])
    section("Skills", [", ".join(data.get("skills", []))])
    section("Education", data.get("education", []))
    section("Projects", [f'{p.get("name","")} {p.get("link","")}\n{p.get("details","")}' for p in data.get("projects", [])])
    section("Certifications", data.get("certifications", []))
    doc.build(story)
    response = make_response(buff.getvalue())
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
    return response

def _docx_response(data, template, filename):
    try:
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
    except ImportError:
        flash("Word export requires python-docx. Install the project requirements.", "error")
        return redirect(url_for("resume_builder.index"))
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Inches(.55); sec.bottom_margin = Inches(.55)
    accent = template["color"].lstrip("#")
    p = doc.add_paragraph()
    r = p.add_run(data.get("name") or "Your Name"); r.bold = True; r.font.size = Pt(23); r.font.color.rgb = RGBColor.from_string(accent)
    contact = " | ".join(x for x in [data.get("headline"), data.get("email"), data.get("phone"), data.get("location"), data.get("website")] if x)
    if contact: doc.add_paragraph(contact)
    def heading(label):
        p = doc.add_heading(label, level=2)
        for run in p.runs: run.font.color.rgb = RGBColor.from_string(accent); run.font.size = Pt(11)
    def para(text):
        if text: doc.add_paragraph(str(text))
    if data.get("summary"): heading("Professional Summary"); para(data["summary"])
    if data.get("experiences"):
        heading("Experience")
        for e in data["experiences"]:
            para(" | ".join(x for x in [e.get("role"), e.get("company"), e.get("dates")] if x))
            para(e.get("details"))
    if data.get("skills"): heading("Skills"); para(", ".join(data["skills"]))
    if data.get("education"): heading("Education"); [para(x) for x in data["education"]]
    if data.get("projects"):
        heading("Projects")
        for p in data["projects"]: para(" — ".join(x for x in [p.get("name"), p.get("link"), p.get("details")] if x))
    if data.get("certifications"): heading("Certifications"); [para(x) for x in data["certifications"]]
    buff = io.BytesIO(); doc.save(buff)
    response = make_response(buff.getvalue())
    response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}.docx"'
    return response
