# HireLens AI build verification

Build date: 2026-12-17

## Checks completed in the build environment

- Python source compilation (`python -m compileall -q .`): passed.
- Jinja template parsing: passed for all 17 HTML templates.
- Template `url_for(...)` endpoint reference scan: passed; no missing endpoint references.
- JavaScript syntax (`node --check`): passed for all bundled JavaScript files.
- PDF and DOCX text extraction using the included sample documents: passed.
- Resume parsing and local ATS scoring smoke tests: passed for both sample files.
- Resume editor form-data normalization smoke test: passed, including repeatable experience JSON.
- ZIP integrity: checked when the final archive was packaged.

## Checks not completed here

The build environment does not have Flask, Flask-Login, Flask-SQLAlchemy, Mammoth, or the Google GenAI SDK installed, and package installation is blocked by unavailable network access. Therefore the full Flask integration suite, live browser workflow, database operations, Gemini API call, and Windows Python 3.14 launcher have **not** been executed in this environment.

After extracting the project on Windows:

1. Run `START_HIRELENS.bat` to create the virtual environment, install requirements and start the site.
2. Open `http://127.0.0.1:5000`.
3. Run `VERIFY_HIRELENS.bat` to execute the automated integration tests.
4. Add your own Gemini API key to `.env` to test AI suggestions. The rest of the resume builder and analyzer do not require Gemini.

A passing local test run is required before deploying this application publicly. The included application is intended as a local development project, not a hardened production deployment.
