"""Resume text extraction (PDF via PyMuPDF, DOCX via python-docx) and basic field detection.

Everything here is rule-based and works without any API key.
"""
import re
import zipfile

import docx
import pymupdf as fitz  # PyMuPDF

MAX_PDF_PAGES = 30


class ParseError(Exception):
    """Raised with a message that is safe to show to the user."""


# ---------------------------------------------------------------- file checks
def sniff_type(head: bytes, path=None):
    """Return 'pdf' / 'docx' from the file's real bytes, not its extension (or None)."""
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK") and path:
        try:
            with zipfile.ZipFile(path) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


# ---------------------------------------------------------------- extraction
def extract_text(path, file_type):
    """Return (text, page_count_or_None). Raises ParseError with a friendly message."""
    if file_type == "pdf":
        return _extract_pdf(path)
    if file_type == "docx":
        return _extract_docx(path)
    raise ParseError("Unsupported file type. Upload a PDF or DOCX file.")


def _extract_pdf(path):
    try:
        # Read into memory instead of handing PyMuPDF the path: on Windows a failed
        # open can keep the file locked, which breaks cleanup of rejected uploads.
        with open(path, "rb") as fh:
            doc = fitz.open(stream=fh.read(), filetype="pdf")
    except Exception:
        raise ParseError("This PDF looks corrupted and couldn't be opened. Re-export it and try again.")
    try:
        if doc.needs_pass:
            raise ParseError("This PDF is password-protected. Remove the password and upload it again.")
        pages = doc.page_count
        if pages == 0:
            raise ParseError("This PDF has no pages.")
        text = "\n".join(doc[i].get_text("text") for i in range(min(pages, MAX_PDF_PAGES)))
        return text, pages
    except ParseError:
        raise
    except Exception:
        raise ParseError("We couldn't read the text in this PDF. Try exporting it again from your editor.")
    finally:
        doc.close()


def _extract_docx(path):
    try:
        document = docx.Document(path)
    except Exception:
        raise ParseError("This DOCX looks corrupted and couldn't be opened. Re-save it in Word and try again.")
    lines = [p.text for p in document.paragraphs]
    for table in document.tables:  # many resume templates are laid out in tables
        for row in table.rows:
            seen = set()
            for cell in row.cells:
                if id(cell._tc) in seen:
                    continue
                seen.add(id(cell._tc))
                lines.extend(p.text for p in cell.paragraphs)
    return "\n".join(lines), None


# ---------------------------------------------------------------- contact fields
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w/])(\+?\d[\d\s().-]{7,17}\d)(?![\w/])")
LINK_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in/|github\.com/)[\w./-]+", re.I)
NAME_STOP = {
    "resume", "curriculum", "vitae", "cv", "profile", "summary", "contact", "email", "phone", "address",
    "objective", "experience", "education", "skills", "linkedin", "github", "mobile", "portfolio", "page",
    "projects", "certifications", "references", "declaration",
}


def extract_email(text):
    m = EMAIL_RE.search(text)
    return m.group(0).lower() if m else None


def extract_phone(text):
    for m in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(1))
        if 10 <= len(digits) <= 13 and not re.fullmatch(r"(19|20)\d{2}\D*(19|20)\d{2}", m.group(1).strip()):
            return re.sub(r"\s+", " ", m.group(1)).strip()
    return None


def extract_links(text):
    return list(dict.fromkeys(m.group(0) for m in LINK_RE.finditer(text)))[:4]


def extract_name(text):
    """Best-effort candidate name from the top of the resume.

    Returns (name, confidence) where confidence is 'high', 'medium' or 'none'.
    We never guess a name from an email address or other fields.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()][:12]
    for idx, line in enumerate(lines):
        chunk = re.split(r"[|•·,;(]|\s{3,}|\s-\s", line)[0].strip()
        if not chunk or "@" in chunk or re.search(r"\d", chunk) or len(chunk) > 45:
            continue
        tokens = chunk.replace(".", ". ").split()
        tokens = [t for t in tokens if t]
        if not 2 <= len(tokens) <= 4:
            continue
        if any(t.lower().strip(".:") in NAME_STOP for t in tokens):
            continue
        if not all(re.fullmatch(r"[A-Za-z][A-Za-z.'’-]*", t) for t in tokens):
            continue
        cased = chunk.isupper() or all(t[0].isupper() for t in tokens if len(t) > 2)
        if not cased:
            continue
        name = " ".join(w.capitalize() if chunk.isupper() else w for w in chunk.split())
        return name, ("high" if idx < 3 else "medium")
    return None, "none"


# ---------------------------------------------------------------- sections
SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "objective", "career objective", "about me", "about"],
    "experience": ["experience", "work experience", "professional experience", "employment history",
                   "work history", "internship", "internships", "internship experience"],
    "education": ["education", "academic background", "academics", "education and training", "academic qualifications"],
    "skills": ["skills", "technical skills", "core competencies", "key skills", "skills and tools", "tech stack",
               "soft skills"],
    "projects": ["projects", "academic projects", "personal projects", "key projects"],
    "certifications": ["certifications", "certificates", "licenses", "certifications and licenses", "courses"],
    "achievements": ["achievements", "awards", "honors", "accomplishments", "awards and honors"],
    "languages": ["languages"],
}
_ALIAS_LOOKUP = {a: sec for sec, aliases in SECTION_ALIASES.items() for a in aliases}


def _heading_key(line):
    norm = re.sub(r"[^a-z& ]", "", line.lower()).replace("&", "and")
    norm = re.sub(r"\s+", " ", norm).strip()
    return _ALIAS_LOOKUP.get(norm) if 0 < len(line) <= 40 else None


def split_sections(text):
    """Return {section_name: text} for recognised headings, in document order."""
    sections, current, buf = {}, None, []
    for line in text.splitlines():
        stripped = line.strip()
        key = _heading_key(stripped)
        if key:
            if current:
                sections[current] = (sections.get(current, "") + "\n" + "\n".join(buf)).strip()
            current, buf = key, []
        elif current:
            buf.append(line)
    if current:
        sections[current] = (sections.get(current, "") + "\n" + "\n".join(buf)).strip()
    return {k: v for k, v in sections.items() if v}


def parse_resume(text, page_count=None):
    """Structured view of a resume's text. Fields we can't find are None / empty, never invented."""
    name, confidence = extract_name(text)
    sections = split_sections(text)
    skills_block = sections.get("skills", "")
    listed_skills = [s.strip(" -–•▪*:") for s in re.split(r"[,|•;\n▪·]", skills_block)]
    listed_skills = [s for s in listed_skills if 2 <= len(s) <= 40 and len(s.split()) <= 4][:60]
    return {
        "name": name,
        "name_confidence": confidence,
        "email": extract_email(text),
        "phone": extract_phone(text),
        "links": extract_links(text),
        "sections": sorted(sections.keys()),
        "section_text": {k: v[:4000] for k, v in sections.items()},
        "listed_skills": listed_skills,
        "pages": page_count,
        "word_count": len(re.findall(r"\b\w+\b", text)),
    }
