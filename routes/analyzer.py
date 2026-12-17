"""Resume analyzer + saved resumes library.

Every record is looked up through the signed-in user, so one user can never open another
user's resume, extracted text or file (they get a 404).
"""
import os
import uuid
from pathlib import Path

import mammoth
from flask import (Blueprint, abort, current_app, flash, make_response, redirect, render_template,
                   request, send_file, url_for)
from flask_login import current_user
from sqlalchemy import or_
from werkzeug.utils import secure_filename

from models.models import JobDescription, Resume, ResumeAnalysis, db
from modules.resume_analyzer import analyze_resume
from modules.resume_parser import ParseError, extract_text, parse_resume, sniff_type
from utils import log_activity, owned_or_404, roles_required

bp = Blueprint("analyzer", __name__, url_prefix="/analyzer")

MAX_JD_CHARS = 20000
MIN_TEXT_CHARS = 80
MIME = {"pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


# ------------------------------------------------------------------ helpers
def _user_dir():
    d = Path(current_app.config["UPLOAD_FOLDER"]) / str(current_user.id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resume_path(resume):
    """Absolute path of a stored file; refuses anything outside the user's upload folder."""
    base = (Path(current_app.config["UPLOAD_FOLDER"]) / str(resume.user_id)).resolve()
    path = (base / (resume.stored_filename or "")).resolve()
    if base not in path.parents or not path.is_file():
        abort(404)
    return path


def _save_upload(file_storage):
    """Validate and store an upload. Returns (stored_name, file_type, original_name, path)."""
    original = secure_filename(file_storage.filename or "")
    if not original:
        raise ParseError("Choose a resume file to upload.")
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if ext not in current_app.config["ALLOWED_EXTENSIONS"]:
        raise ParseError("Only PDF and DOCX files are supported.")
    stored = f"{uuid.uuid4().hex}.{ext}"
    path = _user_dir() / stored
    file_storage.save(path)
    try:
        if path.stat().st_size == 0:
            raise ParseError("That file is empty. Choose a different file.")
        with open(path, "rb") as fh:
            real = sniff_type(fh.read(8), path)
        if real != ext:
            raise ParseError("That file isn't a valid PDF or DOCX, even though its name says it is.")
    except ParseError:
        path.unlink(missing_ok=True)
        raise
    return stored, ext, original, path


def _clean_jd(form):
    jd = (form.get("job_description") or "").strip()
    role = " ".join((form.get("target_role") or "").split())[:200]
    return jd[:MAX_JD_CHARS], role


def _store_analysis(resume, jd_text, role):
    jd_row = None
    if jd_text:
        jd_row = JobDescription(user_id=current_user.id, title=role or None, text=jd_text, source="pasted")
        db.session.add(jd_row)
        db.session.flush()
    result = analyze_resume(resume.extracted_text, resume.parsed_data, jd_text or None, role or None)
    analysis = ResumeAnalysis(
        user_id=current_user.id, resume_id=resume.id, job_description_id=jd_row.id if jd_row else None,
        target_role=role or None, ats_score=result["scores"]["ats"], match_score=result["scores"]["match"],
        skill_match=result["scores"]["skill_match"], result=result, ai_used=False)
    db.session.add(analysis)
    return analysis


def _own_analysis(analysis_id):
    return owned_or_404(ResumeAnalysis, analysis_id)


# ------------------------------------------------------------------ upload + analyze
@bp.get("/")
@roles_required("student")
def index():
    return render_template("analyzer.html", form={}, matcher_mode=False)


@bp.get("/matcher")
@roles_required("student")
def matcher():
    """A focused entry point for comparing a resume with a job description.

    It reuses the analyzer's secure upload and analysis pipeline rather than maintaining
    a second, inconsistent implementation.
    """
    return render_template("analyzer.html", form={}, matcher_mode=True)


@bp.post("/analyze")
@roles_required("student")
def analyze():
    jd_text, role = _clean_jd(request.form)
    form = {"target_role": role, "job_description": jd_text, "title": (request.form.get("title") or "").strip()[:200]}
    file = request.files.get("resume")
    path = None
    try:
        if not file or not file.filename:
            raise ParseError("Choose a resume file to upload.")
        stored, ext, original, path = _save_upload(file)
        text, pages = extract_text(path, ext)
        if len(text.strip()) < MIN_TEXT_CHARS:
            raise ParseError("We couldn't find readable text in this file. If it's a scan or an image, "
                             "export a text-based PDF or upload the DOCX instead.")
    except ParseError as exc:
        if path:
            path.unlink(missing_ok=True)
        flash(str(exc), "error")
        return render_template("analyzer.html", form=form), 400

    text = text.replace("\x00", "")
    parsed = parse_resume(text, pages)
    title = form["title"] or Path(original).stem.replace("_", " ").replace("-", " ")[:200]
    resume = Resume(user_id=current_user.id, title=title, source="uploaded", original_filename=original,
                    stored_filename=stored, file_type=ext, extracted_text=text, parsed_data=parsed)
    db.session.add(resume)
    db.session.flush()
    analysis = _store_analysis(resume, jd_text, role)
    log_activity("analysis", f"Analyzed “{title}”" + (f" for {role}" if role else ""))
    db.session.commit()
    flash("Analysis saved to your resumes.", "success")
    return redirect(url_for("analyzer.view", analysis_id=analysis.id))


@bp.post("/<int:analysis_id>/reanalyze")
@roles_required("student")
def reanalyze(analysis_id):
    """Run a new analysis on an already-saved resume, e.g. against a different job."""
    prev = _own_analysis(analysis_id)
    jd_text, role = _clean_jd(request.form)
    if not jd_text:
        flash("Paste a job description to compare against.", "error")
        return redirect(url_for("analyzer.view", analysis_id=prev.id))
    new = _store_analysis(prev.resume, jd_text, role)
    log_activity("analysis", f"Matched “{prev.resume.title}”" + (f" to {role}" if role else " to a job description"))
    db.session.commit()
    flash("New analysis saved.", "success")
    return redirect(url_for("analyzer.view", analysis_id=new.id))


# ------------------------------------------------------------------ view + files
@bp.get("/<int:analysis_id>")
@roles_required("student")
def view(analysis_id):
    analysis = _own_analysis(analysis_id)
    siblings = (ResumeAnalysis.query.filter_by(resume_id=analysis.resume_id, user_id=current_user.id)
                .order_by(ResumeAnalysis.created_at.desc()).all())
    return render_template("analysis_view.html", a=analysis, resume=analysis.resume,
                           result=analysis.result or {}, siblings=siblings)


@bp.get("/<int:analysis_id>/file")
@roles_required("student")
def file(analysis_id):
    """The original uploaded PDF, shown inline in the viewer."""
    resume = _own_analysis(analysis_id).resume
    if resume.file_type != "pdf":
        abort(404)
    return send_file(_resume_path(resume), mimetype=MIME["pdf"], conditional=True,
                     download_name=resume.original_filename)


@bp.get("/<int:analysis_id>/download")
@roles_required("student")
def download(analysis_id):
    resume = _own_analysis(analysis_id).resume
    return send_file(_resume_path(resume), mimetype=MIME[resume.file_type], as_attachment=True,
                     download_name=resume.original_filename)


@bp.get("/<int:analysis_id>/preview")
@roles_required("student")
def preview(analysis_id):
    """DOCX converted to HTML for the viewer. Served with a locked-down CSP and zoom via ?zoom=."""
    resume = _own_analysis(analysis_id).resume
    if resume.file_type != "docx":
        abort(404)
    try:
        zoom = min(200, max(50, int(request.args.get("zoom", 100))))
    except ValueError:
        zoom = 100
    try:
        with open(_resume_path(resume), "rb") as fh:
            body = mammoth.convert_to_html(fh).value
    except Exception:
        body = "<p>This document couldn't be previewed. Download the original to view it.</p>"
    html = (f"<!doctype html><meta charset='utf-8'><style>body{{font:15px/1.5 Georgia,serif;color:#111;"
            f"margin:0;padding:28px 34px;background:#fff;zoom:{zoom}%}}img{{max-width:100%}}table{{border-collapse:collapse}}"
            f"td,th{{border:1px solid #ddd;padding:4px 8px}}</style>{body}")
    resp = make_response(html)
    resp.headers["Content-Security-Policy"] = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp


# ------------------------------------------------------------------ library
@bp.get("/history")
@roles_required("student")
def history():
    q = (request.args.get("q") or "").strip()[:100]
    ftype = request.args.get("type", "")
    page = request.args.get("page", 1, type=int)
    query = (ResumeAnalysis.query.join(Resume, ResumeAnalysis.resume_id == Resume.id)
             .filter(ResumeAnalysis.user_id == current_user.id))
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Resume.title.ilike(like), Resume.original_filename.ilike(like),
                                 ResumeAnalysis.target_role.ilike(like)))
    if ftype in ("pdf", "docx"):
        query = query.filter(Resume.file_type == ftype)
    total_all = ResumeAnalysis.query.filter_by(user_id=current_user.id).count()
    pagination = query.order_by(ResumeAnalysis.created_at.desc()).paginate(page=page, per_page=12, error_out=False)
    return render_template("history.html", pagination=pagination, q=q, ftype=ftype, total_all=total_all)


@bp.post("/<int:analysis_id>/delete")
@roles_required("student")
def delete(analysis_id):
    analysis = _own_analysis(analysis_id)
    resume = analysis.resume
    title = resume.title
    path = None
    try:
        path = _resume_path(resume)
    except Exception:
        pass
    jd_ids = {a.job_description_id for a in resume.analyses if a.job_description_id}
    db.session.delete(resume)  # cascades to every analysis of this resume
    db.session.flush()
    for jd in JobDescription.query.filter(JobDescription.id.in_(jd_ids), JobDescription.user_id == current_user.id):
        db.session.delete(jd)
    log_activity("resume_delete", f"Deleted “{title}” and its analyses")
    db.session.commit()
    if path:
        path.unlink(missing_ok=True)
    flash(f"Deleted “{title}”.", "success")
    return redirect(url_for("analyzer.history"))
