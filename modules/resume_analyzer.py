"""Rule-based resume analysis. Works with no API key.

The ATS score is HireLens' own *estimate* of compatibility. It is not the score any real
applicant tracking system would produce.
"""
import re
from collections import Counter

DISCLAIMER = ("This is an estimated compatibility score based on common ATS-friendly practices. "
              "Real applicant tracking systems differ, so use it as guidance, not a guarantee.")

# Canonical display name -> extra aliases. Matching is case-insensitive on whole terms.
TECH_SKILLS = {
    "Python": [], "Java": [], "JavaScript": ["js"], "TypeScript": [], "C++": [], "C#": [], "PHP": [], "Ruby": [],
    "Kotlin": [], "Swift": [], "Rust": [], "Scala": [], "MATLAB": [], "SQL": [], "NoSQL": [], "HTML": ["html5"],
    "CSS": ["css3"], "React": ["react.js", "reactjs"], "Angular": [], "Vue": ["vue.js"], "Node.js": ["nodejs", "node"],
    "Express": ["express.js"], "Django": [], "Flask": [], "FastAPI": [], "Spring Boot": ["spring"], "Bootstrap": [],
    "Tailwind": ["tailwind css"], "jQuery": [], "REST APIs": ["rest api", "restful", "rest"], "GraphQL": [],
    "MySQL": [], "PostgreSQL": ["postgres"], "MongoDB": [], "SQLite": [], "Redis": [], "Oracle": [],
    "Firebase": [], "AWS": ["amazon web services"], "Azure": [], "GCP": ["google cloud"], "Docker": [],
    "Kubernetes": ["k8s"], "Terraform": [], "Jenkins": [], "CI/CD": ["ci cd"], "Git": [], "GitHub": [],
    "Linux": [], "Bash": ["shell scripting"], "Machine Learning": ["ml"], "Deep Learning": [],
    "NLP": ["natural language processing"], "Computer Vision": [], "TensorFlow": [], "PyTorch": [],
    "scikit-learn": ["sklearn"], "Pandas": [], "NumPy": [], "Data Analysis": ["data analytics"],
    "Data Visualization": [], "Tableau": [], "Power BI": ["powerbi"], "Excel": ["microsoft excel", "ms excel"],
    "Statistics": [], "ETL": [], "Spark": ["pyspark"], "Hadoop": [], "Kafka": [], "Airflow": [],
    "Data Structures": [], "Algorithms": [], "OOP": ["object-oriented programming", "object oriented programming"],
    "Microservices": [], "Agile": [], "Scrum": [], "JIRA": [], "Unit Testing": ["unit tests"], "Selenium": [],
    "Postman": [], "Figma": [], "Photoshop": [], "UI/UX": ["ux design", "ui design"], "Android": [], "iOS": [],
    "Flutter": [], "React Native": [], "Cybersecurity": ["information security"], "Networking": [],
    "Salesforce": [], "SAP": [], "Google Analytics": [], "SEO": [], "Content Writing": [],
    "Digital Marketing": [], "Social Media": [], "CRM": [], "Project Management": [], "Financial Analysis": [],
    "Accounting": [], "Budgeting": [], "Customer Service": [], "Sales": [], "Recruiting": [],
    "Technical Writing": [], "Research": [], "Public Speaking": [], "Microsoft Office": ["ms office"],
}
SOFT_SKILLS = {
    "Communication": [], "Leadership": [], "Teamwork": ["team player", "collaboration"],
    "Problem Solving": ["problem-solving"], "Critical Thinking": [], "Time Management": [],
    "Adaptability": [], "Creativity": [], "Attention to Detail": ["detail-oriented", "detail oriented"],
    "Analytical Skills": ["analytical thinking"], "Organization": ["organizational skills"],
    "Decision Making": [], "Mentoring": [], "Negotiation": [], "Presentation": ["presentation skills"],
}

ACTION_VERBS = set("""achieved administered analyzed analysed architected automated built collaborated completed
configured contributed coordinated created debugged delivered deployed designed developed directed drove enhanced
established evaluated executed expanded facilitated generated implemented improved increased initiated integrated
launched led maintained managed mentored migrated monitored negotiated optimized organized orchestrated owned
planned presented produced programmed reduced refactored resolved reviewed scaled secured shipped simplified
solved spearheaded streamlined supported tested trained transformed troubleshot upgraded wrote""".split())

STOPWORDS = set("""about above after again also and are because been before being between both but can could did does
doing down during each few for from further had has have having her here him his how into its just more most must
need not now off once only other our out over own same she should some such than that the their them then there
these they this those through too under until very was were what when where which while who whom why will with
would you your able including etc work working role team teams company experience years year strong ability
required requirements preferred responsibilities qualifications skills knowledge candidate position job looking
join help ensure using use used new best good great well plus related relevant across within""".split())

BULLET_RE = re.compile(r"^\s*[•\-–—*▪●◦·»>]\s*")
DEGREE_RE = re.compile(r"\b(ph\.?d|doctorate|master|m\.?tech|m\.?sc|mba|m\.?s\b|m\.?e\b|bachelor|b\.?tech|b\.?e\b|"
                       r"b\.?sc|b\.?s\b|bca|mca|diploma|associate)\b", re.I)


def _term_regex(term):
    return re.compile(r"(?<![A-Za-z0-9+#])" + re.escape(term) + r"(?![A-Za-z0-9+#])", re.I)


_SKILL_PATTERNS = {canon: [_term_regex(t) for t in [canon] + aliases] for canon, aliases in TECH_SKILLS.items()}
_SOFT_PATTERNS = {canon: [_term_regex(t) for t in [canon] + aliases] for canon, aliases in SOFT_SKILLS.items()}


def find_skills(text, soft=False):
    patterns = _SOFT_PATTERNS if soft else _SKILL_PATTERNS
    return sorted(c for c, pats in patterns.items() if any(p.search(text) for p in pats))


def _top_keywords(text, limit=25):
    words = re.findall(r"[A-Za-z][A-Za-z+#.-]{3,}", text.lower())
    counts = Counter(w.strip(".-") for w in words if w.strip(".-") not in STOPWORDS)
    return [w for w, c in counts.most_common(60) if c >= 2][:limit]


def _bullet_lines(text, sections):
    lines = [l for l in text.splitlines() if l.strip()]
    bullets = [BULLET_RE.sub("", l).strip() for l in lines if BULLET_RE.match(l)]
    if len(bullets) < 3:  # PDFs often drop bullet glyphs: treat long lines in experience/projects as bullets
        body = "\n".join(sections.get(k, "") for k in ("experience", "projects"))
        bullets += [l.strip() for l in body.splitlines() if len(l.split()) >= 6]
    return [b for b in bullets if b]


def _label(score):
    return "Strong" if score >= 80 else "Good" if score >= 60 else "Needs work" if score >= 40 else "Weak"


def analyze_resume(text, parsed, job_description=None, target_role=None):
    """Return a structured analysis dict. `parsed` comes from resume_parser.parse_resume."""
    words = parsed["word_count"]
    sections = parsed.get("section_text", {})
    found_sections = set(parsed.get("sections", []))
    skills = find_skills(text)
    soft = find_skills(text, soft=True)
    bullets = _bullet_lines(text, sections)
    verb_hits = sum(1 for b in bullets if b.split() and b.split()[0].lower().strip(",.") in ACTION_VERBS)
    quantified = sum(1 for b in bullets if re.search(r"\d|%|\$|₹", b))
    verb_pct = round(100 * verb_hits / len(bullets)) if bullets else 0
    pages = parsed.get("pages")

    strengths, weaknesses, formatting, suggestions = [], [], [], []

    # --- Contact (20)
    contact = 0
    if parsed["email"]:
        contact += 8; strengths.append("A professional email address is easy to find.")
    else:
        weaknesses.append("No email address was detected."); suggestions.append("Add your email address at the top of the resume.")
    if parsed["phone"]:
        contact += 6
    else:
        weaknesses.append("No phone number was detected."); suggestions.append("Add a phone number to the header.")
    if parsed["name"]:
        contact += 6
    else:
        weaknesses.append("We couldn't identify your name at the top of the document.")
        formatting.append("Put your full name on its own line at the very top, in plain text.")

    # --- Structure (35)
    structure = 0
    weights = {"experience": 10, "education": 8, "skills": 8, "summary": 5}
    missing = []
    for sec, w in weights.items():
        if sec in found_sections:
            structure += w
        else:
            missing.append(sec)
    if found_sections & {"projects", "certifications"}:
        structure += 4
    elif "experience" in missing:
        missing.append("projects")
    for sec in missing:
        if sec in ("experience", "education", "skills"):
            weaknesses.append(f"No clear “{sec.title()}” section heading was detected.")
            formatting.append(f"Use a standard heading such as “{sec.title()}” so ATS software can find the section.")
        elif sec == "summary":
            suggestions.append("Add a 2–4 sentence professional summary tailored to the role.")
    if structure >= 28:
        strengths.append("Standard section headings make the resume easy to parse.")

    # --- Length (15)
    if 350 <= words <= 900:
        length = 15; strengths.append("The length is in a comfortable range for one to two pages.")
    elif words < 350:
        length = max(0, round(15 * words / 350))
        weaknesses.append(f"The resume is short ({words} words). Recruiters usually want more detail on experience and skills.")
    else:
        length = max(5, 15 - round((words - 900) / 120))
        weaknesses.append(f"The resume is long ({words} words). Trim older or less relevant details.")
    if pages and pages > 2:
        formatting.append(f"The resume runs {pages} pages. Aim for one page, or two for extensive experience.")

    # --- Content quality (15)
    content = 0
    if len(bullets) >= 5:
        content += 5
    else:
        weaknesses.append("Few bullet points were detected. Bullets make achievements easier to scan.")
        formatting.append("List responsibilities and results as short bullet points.")
    if bullets and verb_pct >= 50:
        content += 5; strengths.append(f"{verb_pct}% of bullets start with a strong action verb.")
    elif bullets:
        content += round(5 * verb_pct / 50)
        suggestions.append("Start more bullets with action verbs such as “built”, “led” or “improved”.")
    if quantified >= 2:
        content += 5; strengths.append("Several bullets include numbers, which makes impact concrete.")
    else:
        content += min(quantified, 1) * 2
        suggestions.append("Where it's true, add measurable results (time saved, users served, accuracy, scale). Don't invent figures.")
    if len(skills) >= 6:
        strengths.append(f"{len(skills)} recognisable technical skills were found.")
    elif len(skills) < 3:
        weaknesses.append("Few recognisable technical skills were found.")
        suggestions.append("Add a dedicated Skills section listing the tools and technologies you actually use.")

    # --- Formatting (15)
    fmt = 15
    non_ascii = sum(1 for ch in text if ord(ch) > 127 and ch not in "•–—’“”▪●◦·₹é")
    if words and non_ascii / max(1, len(text)) > 0.02:
        fmt -= 5; formatting.append("Many unusual symbols were found. Replace icons and decorative characters with plain text.")
    lines = [l for l in text.splitlines() if l.strip()]
    short = sum(1 for l in lines if len(l.split()) <= 2)
    if lines and short / len(lines) > 0.55:
        fmt -= 5; formatting.append("Lots of very short lines suggest columns or tables. Single-column layouts parse most reliably.")
    if pages and pages > 2:
        fmt -= 5
    fmt = max(0, fmt)
    if fmt == 15:
        strengths.append("The text extracted cleanly, which is a good sign for ATS parsing.")

    ats = max(0, min(100, contact + structure + length + content + fmt))
    categories = [
        {"key": "contact", "label": "Contact details", "score": contact, "max": 20},
        {"key": "structure", "label": "Sections & structure", "score": structure, "max": 35},
        {"key": "length", "label": "Length", "score": length, "max": 15},
        {"key": "content", "label": "Content quality", "score": content, "max": 15},
        {"key": "formatting", "label": "Formatting", "score": fmt, "max": 15},
    ]

    result = {
        "method": "keyword-rules", "disclaimer": DISCLAIMER,
        "scores": {"ats": round(ats, 1), "ats_label": _label(ats), "match": None, "skill_match": None},
        "categories": categories,
        "contact": {k: parsed.get(k) for k in ("name", "name_confidence", "email", "phone", "links")},
        "sections": {"found": sorted(found_sections),
                     "missing": [s for s in ("summary", "experience", "education", "skills", "projects") if s not in found_sections]},
        "skills_found": skills, "soft_skills_found": soft,
        "stats": {"words": words, "pages": pages, "bullets": len(bullets), "action_verb_pct": verb_pct,
                  "quantified_bullets": quantified},
        "jd": None,
        "strengths": strengths, "weaknesses": weaknesses, "formatting": formatting,
        "keywords": [], "suggestions": suggestions,
    }
    if job_description and job_description.strip():
        _add_job_match(result, text, sections, job_description, target_role)
    return result


def _add_job_match(result, text, sections, jd, target_role):
    resume_lower = text.lower()
    required = find_skills(jd)
    have = set(result["skills_found"])
    matched = [s for s in required if s in have]
    missing = [s for s in required if s not in have]
    skill_pct = round(100 * len(matched) / len(required), 1) if required else None

    jd_terms = [t for t in _top_keywords(jd) if t not in {s.lower() for s in required}]
    term_hits = [t for t in jd_terms if re.search(r"\b" + re.escape(t) + r"\b", resume_lower)]
    term_gaps = [t for t in jd_terms if t not in term_hits][:12]
    term_pct = round(100 * len(term_hits) / len(jd_terms), 1) if jd_terms else None

    parts = [(skill_pct, 0.7), (term_pct, 0.3)]
    avail = [(v, w) for v, w in parts if v is not None]
    match = round(sum(v * w for v, w in avail) / sum(w for _, w in avail), 1) if avail else None

    exp_text = sections.get("experience", "").lower()
    exp_terms = [t for t in (jd_terms + [s.lower() for s in required]) if t]
    if exp_text and exp_terms:
        hit = sum(1 for t in exp_terms if re.search(r"(?<![a-z0-9+#])" + re.escape(t) + r"(?![a-z0-9+#])", exp_text))
        exp_score = round(100 * hit / len(exp_terms))
        exp = {"score": exp_score, "note": f"{hit} of {len(exp_terms)} job keywords appear in your experience section."}
    elif not exp_text:
        exp = {"score": None, "note": "No experience section was detected, so relevance couldn't be estimated."}
    else:
        exp = {"score": None, "note": "The job description had too few keywords to estimate this."}

    jd_wants_degree = bool(DEGREE_RE.search(jd))
    edu_text = sections.get("education", "")
    has_degree = bool(DEGREE_RE.search(edu_text))
    if not edu_text:
        edu = {"label": "Not detected", "note": "No education section was detected."}
    elif jd_wants_degree and has_degree:
        edu = {"label": "Likely meets", "note": "The job mentions a degree and your education section lists one. Check the exact level required."}
    elif jd_wants_degree:
        edu = {"label": "Check", "note": "The job mentions a degree, but no degree was recognised in your education section."}
    else:
        edu = {"label": "No degree requirement found", "note": "The job description doesn't clearly ask for a specific degree."}

    result["scores"]["match"] = match
    result["scores"]["skill_match"] = skill_pct
    result["jd"] = {"target_role": target_role, "required_skills": required, "matched": matched, "missing": missing,
                    "keyword_gaps": term_gaps, "experience_relevance": exp, "education_relevance": edu}
    result["keywords"] = [f"Consider using “{k}” if it truthfully describes your work." for k in (missing[:6] + term_gaps[:6])]
    if missing:
        result["suggestions"].append("Skills the job asks for that we didn't find: " + ", ".join(missing[:8])
                                     + ". Add them only if you genuinely have them.")
    if match is not None and match >= 70:
        result["strengths"].append("Your resume covers most of the skills and keywords in this job description.")
    elif match is not None and match < 40:
        result["weaknesses"].append("Your resume covers few of the skills and keywords in this job description.")
