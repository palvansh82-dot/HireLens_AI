"""Role-aware dashboard. Every number comes from the database."""
from datetime import timedelta

from flask import Blueprint, render_template
from flask_login import current_user, login_required
from sqlalchemy import func

from models.models import ActivityLog, Candidate, Resume, ResumeAnalysis, User, db, utcnow
from navigation import quick_actions_for

bp = Blueprint("dashboard", __name__)

BUCKETS = [("0–39", 0, 40), ("40–59", 40, 60), ("60–79", 60, 80), ("80–100", 80, 101)]


def _stat(key, label, value, icon, suffix="", decimals=0, hint=None, ring=False):
    return dict(key=key, label=label, value=value, icon=icon, suffix=suffix,
                decimals=decimals, hint=hint, ring=ring)


def _analyses_query(user):
    q = db.session.query(ResumeAnalysis)
    return q if user.role == "admin" else q.filter(ResumeAnalysis.user_id == user.id)


def build_stats(user):
    analyses = _analyses_query(user)
    analyzed = analyses.count()
    avg = db.session.query(func.avg(ResumeAnalysis.ats_score)).select_from(ResumeAnalysis).filter(
        ResumeAnalysis.ats_score.isnot(None))
    if user.role != "admin":
        avg = avg.filter(ResumeAnalysis.user_id == user.id)
    avg_ats = avg.scalar()
    avg_card = _stat("avg_ats", "Average ATS score", round(avg_ats, 1) if avg_ats is not None else None,
                     "target", suffix="/100", decimals=1, ring=True,
                     hint="Estimated compatibility, not a real ATS result")
    analyzed_card = _stat("analyzed", "Resumes analyzed", analyzed, "scan")

    if user.role == "admin":
        return [
            _stat("users", "Registered users", User.query.count(), "users"),
            analyzed_card, avg_card,
            _stat("candidates", "Candidates evaluated", Candidate.query.count(), "user-check"),
        ]
    if user.role == "recruiter":
        mine = Candidate.query.filter_by(recruiter_id=user.id)
        return [
            _stat("candidates", "Candidates evaluated", mine.count(), "user-check"),
            _stat("shortlisted", "Shortlisted", mine.filter_by(status="shortlisted").count(), "check-circle"),
            analyzed_card, avg_card,
        ]
    built = Resume.query.filter_by(user_id=user.id, source="built").count()
    matched = analyses.filter(ResumeAnalysis.job_description_id.isnot(None)).count()
    return [analyzed_card, avg_card,
            _stat("created", "Resumes created", built, "edit"),
            _stat("matches", "Job matches run", matched, "target")]


def build_charts(user):
    """Return chart payloads. Admins only ever see aggregated data, never individual records."""
    q = _analyses_query(user)
    scored = [r for r in q.filter(ResumeAnalysis.ats_score.isnot(None)).all()]

    buckets = [sum(1 for r in scored if lo <= r.ats_score < hi) for _, lo, hi in BUCKETS]
    distribution = {"labels": [b[0] for b in BUCKETS], "values": buckets, "total": len(scored)}

    if user.role == "admin":
        since = utcnow() - timedelta(days=13)
        days = [(since + timedelta(days=i)).date() for i in range(14)]
        counts = {d: 0 for d in days}
        for (created,) in db.session.query(ResumeAnalysis.created_at).filter(ResumeAnalysis.created_at >= since.replace(hour=0, minute=0, second=0)):
            if created.date() in counts:
                counts[created.date()] += 1
        primary = {"kind": "volume", "title": "Analyses per day", "subtitle": "Last 14 days, all users",
                   "labels": [d.strftime("%d %b") for d in days], "values": [counts[d] for d in days]}
    else:
        recent = (q.filter(ResumeAnalysis.ats_score.isnot(None))
                  .order_by(ResumeAnalysis.created_at.desc()).limit(12).all())[::-1]
        primary = {"kind": "trend", "title": "ATS score trend", "subtitle": "Your last 12 analyses",
                   "labels": [r.created_at.strftime("%d %b") for r in recent],
                   "values": [round(r.ats_score, 1) for r in recent]}
    return primary, distribution


@bp.get("/dashboard")
@login_required
def index():
    user = current_user
    primary, distribution = build_charts(user)

    recent_analyses = []
    newest_users = []
    if user.role == "admin":
        newest_users = User.query.order_by(User.created_at.desc()).limit(5).all()
        activity = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(8).all()
    else:
        recent_analyses = (ResumeAnalysis.query.filter_by(user_id=user.id)
                           .order_by(ResumeAnalysis.created_at.desc()).limit(5).all())
        activity = (ActivityLog.query.filter_by(user_id=user.id)
                    .order_by(ActivityLog.created_at.desc()).limit(8).all())

    return render_template(
        "dashboard.html",
        stats=build_stats(user), primary=primary, distribution=distribution,
        recent_analyses=recent_analyses, newest_users=newest_users, activity=activity,
        quick_actions=quick_actions_for(user.role),
    )
