"""Generate fictional sample files for testing: python tests/make_samples.py"""
import os
import docx
import pymupdf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")
LINES = [
    ("ALEX MORGAN", 18), ("alex.morgan@example.com | +91 98765 43210 | linkedin.com/in/alexmorgan", 10), ("", 10),
    ("SUMMARY", 12), ("Backend developer with hands-on Python, Flask and SQL experience. Enjoys building reliable APIs.", 10), ("", 10),
    ("EXPERIENCE", 12), ("Software Intern, Sample Labs (2025)", 10),
    ("• Built REST APIs in Flask that served 2,000 daily users", 10),
    ("• Reduced report query time by 35% by adding PostgreSQL indexes", 10),
    ("• Collaborated with a team of four to deploy services using Docker and Git", 10),
    ("• Wrote unit tests that raised coverage from 40% to 80%", 10),
    ("• Automated weekly data exports, saving about three hours per week", 10), ("", 10),
    ("PROJECTS", 12), ("• Developed a resume analyzer using Python and SQLite", 10), ("", 10),
    ("EDUCATION", 12), ("B.Tech in Computer Science, Sample University (2022-2026)", 10), ("", 10),
    ("SKILLS", 12), ("Python, Flask, SQL, PostgreSQL, Docker, Git, HTML, CSS, JavaScript, Communication, Teamwork", 10),
]
JD = ("Backend Developer. We are looking for a developer with Python and Flask experience to build REST APIs. "
      "You will work with PostgreSQL, Docker and AWS, write unit tests and deploy with CI/CD. "
      "Kubernetes knowledge is a plus. Bachelor degree in Computer Science required. Strong communication skills.")


def main():
    os.makedirs(OUT, exist_ok=True)
    pdf = pymupdf.open()
    page = pdf.new_page()
    y = 60
    for text, size in LINES:
        if text:
            page.insert_text((60, y), text, fontsize=size)
        y += size + 8
    pdf.save(os.path.join(OUT, "sample_resume.pdf"))
    d = docx.Document()
    for text, size in LINES:
        d.add_paragraph(text)
    d.save(os.path.join(OUT, "sample_resume.docx"))
    with open(os.path.join(OUT, "sample_job_description.txt"), "w") as fh:
        fh.write(JD)
    with open(os.path.join(OUT, "corrupted.pdf"), "wb") as fh:
        fh.write(b"%PDF-1.4\nthis is not really a pdf")
    open(os.path.join(OUT, "empty.pdf"), "wb").close()
    print("samples written to", OUT)


if __name__ == "__main__":
    main()
