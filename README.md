# HireLens AI — Resume platform

Flask + SQLAlchemy + Flask-Login. The included application provides account registration and login, student resume tools, an ATS analyzer, saved resume history, a template gallery and resume builder, profile management, and role-aware dashboard navigation. Recruiter/admin navigation entries are shown only when their feature blueprints are installed.

## Setup (Windows PowerShell)

```powershell
cd HireLens_AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt
Copy-Item .env.example .env           # add GEMINI_API_KEY to enable AI writing suggestions
flask --app app create-demo-users     # student@ / recruiter@ / admin@hirelens.test, password HireLens123
flask --app app run --debug
```

Open **http://127.0.0.1:5000** (public landing page; sign in or create an account from there).

To create a real admin instead of the demo one: `flask --app app create-admin`.
Demo accounts are for local testing only; do not create them on a public server.

## Resume analyzer and saved resumes (students)

1. **Resume analyzer** (sidebar): upload a PDF or DOCX, optionally add a target role and job description.
2. The file and its analysis are saved to your account. Open **Saved resumes** to search, filter, view, download or delete them.
3. The viewer shows your original file on the left (PDF embedded, DOCX converted) with zoom, an "Extracted text" tab,
   and the candidate profile, estimated ATS score, skills, matched/missing skills and feedback on the right.
4. On any saved resume you can paste another job description to run a new analysis on the same file.

ATS analysis is rule-based and runs locally without an API key. Gemini is used only for optional resume-writing suggestions when configured.
Sample files for manual testing are in `tests/sample_data/` (regenerate with `python tests/make_samples.py`).
The application includes a **Back to dashboard** link in the top bar.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Covers accounts, CSRF, role gates and ownership; PDF/DOCX parsing and name/email/phone extraction; scoring and job matching;
upload validation (wrong type, empty, corrupted, disguised files, path traversal); saved-resume viewing, search, delete
and re-analysis; and that one user can never open another user's resume or files.

## Notes

- Database: SQLite at `instance/hirelens.db`. Set `DATABASE_URL` for PostgreSQL or MySQL. Tables are created on start;
  add Flask-Migrate before changing models in production.
- `SECRET_KEY` comes from `.env`, or is generated once into `instance/secret_key`. Nothing secret is in source.
- Admins cannot self-register. The admin dashboard shows totals only, never another user's resumes.
- ATS scores are estimated compatibility scores, not the score any specific ATS would give.
- Chart.js and DM Sans are bundled in `static/`, so the UI works offline.
- Animations respect the OS "reduce motion" setting.


## Resume Builder and Template Gallery

The project includes an account-protected Resume Studio at `/resume-builder/`.

Features:
- 12 original resume layouts with template search and filters (style, experience level, industry and layout).
- Dedicated template preview before choosing a layout.
- Guided editor for contact details, professional summary, work history, education, skills, projects and certifications.
- Add/remove repeatable experience and project entries.
- Optional Gemini-powered summary and achievement rewriting. AI is disabled until `GEMINI_API_KEY` is configured; suggestions must be reviewed by the user.
- Private saved resumes, edit flow and version snapshots.
- PDF export (ReportLab) and editable DOCX export (python-docx).
- Ownership checks on every saved-resume route and CSRF protection on all write actions.

### Setup on Windows PowerShell

From the folder that contains `app.py`:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY if AI suggestions are wanted.
python -m flask --app app run --debug
```

Open `http://127.0.0.1:5000`. Sign in with a Student account and choose **Resume builder** in the sidebar.

The launcher targets Python 3.14, matching the version reported in your Windows environment. If a binary dependency does not publish a compatible wheel for Python 3.14 on your machine, install Python 3.12 and recreate the virtual environment with `py -3.12 -m venv .venv`. Do not reuse a virtual environment created by a different Python version.

### Tests

```powershell
python -m unittest discover -s tests -v
```

PDF/DOCX exports require the libraries listed in `requirements.txt`. Gemini suggestions additionally require a valid API key and a model name supported by your Google AI account.

### Verify the installation on Windows

After `START_HIRELENS.bat` has installed dependencies, run `VERIFY_HIRELENS.bat` from this folder. It executes the automated test suite for authentication, CSRF, role checks, analyzer parsing/scoring, upload validation, resume template gallery, resume import, editing, ownership and PDF/DOCX export. A green result on your machine is the runtime verification; this source archive was syntax-checked in the build environment, but the full Flask suite must be run in the target Python environment after dependencies are installed.
