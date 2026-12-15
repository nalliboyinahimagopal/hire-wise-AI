"""Generate realistic sample PDF and DOCX resumes for Mechanical and Software/AI roles."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from docx import Document
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

SAMPLE_DIR = Path(__file__).resolve().parent / "resumes"


SAMPLE_RESUMES: list[dict[str, object]] = [
    {
        "filename": "Rohan_Deshmukh_Mechanical_Strong.pdf",
        "lines": [
            "Rohan Deshmukh",
            "Email: rohan.deshmukh.mech@example.com | Phone: +91 98230 11223 | Pune, India",
            "",
            "PROFESSIONAL SUMMARY",
            "Mechanical Design Engineer with 2.5 years of experience in 3D CAD modeling, sheet metal",
            "product development, structural FEA validation, and CNC manufacturing drawings.",
            "",
            "CORE SKILLS",
            "SolidWorks, AutoCAD, CATIA V5, ANSYS Workbench (FEA), GD&T (ASME Y14.5),",
            "Sheet Metal Design, CNC Machining, Manufacturing Processes, DFMEA, Tolerance Stack-Up",
            "",
            "EXPERIENCE",
            "Mechanical Design Engineer | Apex Precision Engineering Pvt. Ltd. (2024 - Present)",
            "- Designed 40+ sheet metal enclosures and welded brackets in SolidWorks & AutoCAD.",
            "- Conducted static structural and thermal FEA simulations in ANSYS, reducing weight by 14%.",
            "- Prepared production drawings with GD&T callouts and coordinated with CNC machining vendors.",
            "",
            "Junior CAD Engineer | Bharat Automotive Systems (2023 - 2024)",
            "- Created parametric 3D assemblies in CATIA and ran DFMEA reviews with quality teams.",
            "",
            "EDUCATION",
            "B.Tech in Mechanical Engineering | College of Engineering Pune (2019 - 2023) | CGPA: 8.6/10",
        ],
    },
    {
        "filename": "Sneha_Kulkarni_Mechanical_Mid.pdf",
        "lines": [
            "Sneha Kulkarni",
            "Email: sneha.kulkarni@example.com | Phone: +91 97654 44556 | Nashik, India",
            "",
            "OBJECTIVE",
            "Mechanical Engineering graduate with 6 months internship in CAD drafting and",
            "production shop-floor support seeking a Junior Mechanical Design Engineer role.",
            "",
            "TECHNICAL SKILLS",
            "SolidWorks, AutoCAD, Manufacturing Processes, MATLAB, MS Excel, Engineering Drawing",
            "",
            "EXPERIENCE",
            "Design Intern | Kirloskar Industrial Components (Jan 2025 - Jun 2025)",
            "- Assisted senior engineers with 2D AutoCAD drafting and SolidWorks part modeling.",
            "- Documented bill of materials (BOM) and observed lathe and milling operations.",
            "",
            "ACADEMIC PROJECT",
            "Design and Fabrication of Solar-Assisted Grain Dryer (Final Year Mechanical Project)",
            "- Modeled assembly in SolidWorks and calculated heat transfer efficiency.",
            "",
            "EDUCATION",
            "B.E. in Mechanical Engineering | Savitribai Phule Pune University (2021 - 2025) | 8.1 CGPA",
        ],
    },
    {
        "filename": "Vikram_Nair_Civil_Mismatch.pdf",
        "lines": [
            "Vikram Nair",
            "Email: vikram.nair.civil@example.com | Phone: +91 94470 88990 | Kochi, India",
            "",
            "PROFESSIONAL SUMMARY",
            "Civil Site & Structural Engineer with 3 years of experience in RCC building construction,",
            "quantity surveying, and residential project supervision.",
            "",
            "SKILLS",
            "STAAD.Pro, Revit Architecture, Concrete Mix Design, Surveying, BOQ Estimation, MS Project",
            "",
            "EXPERIENCE",
            "Site Civil Engineer | Malabar Infra Builders (2023 - Present)",
            "- Supervised foundation piling, reinforcement bar bending schedules, and concrete curing.",
            "- Prepared structural layouts in STAAD.Pro and managed contractor billing.",
            "",
            "EDUCATION",
            "B.Tech in Civil Engineering | NIT Calicut (2019 - 2023) | CGPA: 8.2/10",
        ],
    },
    {
        "filename": "Ananya_Verma_Python_AI_Strong.pdf",
        "lines": [
            "Ananya Verma",
            "Email: ananya.verma.ai@example.com | Phone: +91 99102 33445 | Bengaluru, India",
            "",
            "PROFESSIONAL SUMMARY",
            "Backend & AI Developer with 2 years of experience building Python REST APIs,",
            "LLM-powered automation pipelines, and relational SQL databases.",
            "",
            "TECHNICAL SKILLS",
            "Python, FastAPI, SQL, PostgreSQL, SQLite, REST APIs, Git, Machine Learning,",
            "LLM APIs (Google Gemini, OpenAI), Streamlit, Docker, Pytest, NLP",
            "",
            "EXPERIENCE",
            "Backend AI Engineer | NovaTech Cloud Labs (2024 - Present)",
            "- Built high-throughput FastAPI microservices and integrated Google Gemini LLM APIs",
            "  for automated document classification and semantic search.",
            "- Wrote automated unit tests with pytest and managed PostgreSQL migrations.",
            "",
            "Python Developer Intern | FinEdge Analytics (2023 - 2024)",
            "- Developed SQL ETL scripts and internal Streamlit monitoring dashboards.",
            "",
            "EDUCATION",
            "B.Tech in Computer Science & Engineering | IIIT Bangalore (2019 - 2023) | CGPA: 8.9/10",
        ],
    },
    {
        "filename": "Karthik_Rao_Python_Mid.pdf",
        "lines": [
            "Karthik Rao",
            "Email: karthik.rao.dev@example.com | Phone: +91 98450 77661 | Hyderabad, India",
            "",
            "SUMMARY",
            "Electronics graduate transitioning into Python backend development with 1 year of",
            "experience writing data scripts and basic Flask web endpoints.",
            "",
            "SKILLS",
            "Python, Flask, SQL, Pandas, NumPy, Git, Linux, HTML",
            "",
            "EXPERIENCE",
            "Junior Software Associate | DataPulse Services (2024 - Present)",
            "- Built internal Python scripts to clean CSV logs and store summaries in SQLite.",
            "- Maintained simple Flask endpoints and versioned code using Git.",
            "",
            "EDUCATION",
            "B.Tech in Electronics & Communication | JNTU Hyderabad (2020 - 2024) | 7.9 CGPA",
        ],
    },
    {
        "filename": "Meera_Patel_Design_Mismatch.pdf",
        "lines": [
            "Meera Patel",
            "Email: meera.patel.ux@example.com | Phone: +91 98980 55443 | Ahmedabad, India",
            "",
            "SUMMARY",
            "Creative UI/UX & Brand Designer with 2 years of experience crafting mobile app",
            "wireframes, marketing graphics, and interactive prototypes.",
            "",
            "SKILLS",
            "Figma, Adobe Photoshop, Adobe Illustrator, Canva, Wireframing, User Research, CSS",
            "",
            "EXPERIENCE",
            "Product Designer | PixelCraft Studio (2024 - Present)",
            "- Designed responsive Figma component libraries and conducted usability testing.",
            "",
            "EDUCATION",
            "B.Des in Visual Communication | NID Ahmedabad (2020 - 2024)",
        ],
    },
]


def _write_pdf(output_path: Path, lines: Sequence[str]) -> None:
    """Render simple clean text lines onto a Letter-size PDF."""
    pdf = canvas.Canvas(str(output_path), pagesize=LETTER)
    _, height = LETTER
    y = height - 54
    pdf.setFont("Helvetica-Bold", 14)

    for index, line in enumerate(lines):
        if index == 1:
            pdf.setFont("Helvetica", 10)
        elif line.isupper() and len(line) > 3:
            pdf.setFont("Helvetica-Bold", 11)
        else:
            pdf.setFont("Helvetica", 10)

        if y < 54:
            pdf.showPage()
            y = height - 54
            pdf.setFont("Helvetica", 10)

        if line:
            pdf.drawString(50, y, line)
        y -= 16

    pdf.save()


def _write_sample_docx(output_path: Path) -> None:
    """Create a sample Word (.docx) Mechanical Engineering resume for DOCX upload testing."""
    doc = Document()
    doc.add_heading("Arjun Mehta", level=1)
    doc.add_paragraph("Email: arjun.mehta.cad@example.com | Phone: +91 98111 22334 | Chennai, India")

    doc.add_heading("Professional Summary", level=2)
    doc.add_paragraph(
        "Mechanical Engineer with 1.5 years of experience in SolidWorks 3D modeling, "
        "sheet metal design, GD&T detailing, and ANSYS static structural analysis."
    )

    doc.add_heading("Core Skills", level=2)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "CAD / CAE"
    table.cell(0, 1).text = "SolidWorks, AutoCAD, ANSYS FEA, CATIA"
    table.cell(1, 0).text = "Manufacturing"
    table.cell(1, 1).text = "GD&T, Sheet Metal Design, CNC Machining, DFMEA"

    doc.add_heading("Experience", level=2)
    doc.add_paragraph(
        "Trainee Mechanical Engineer | Titan Tooling Solutions (2024 - Present)\n"
        "- Built SolidWorks assemblies and sheet metal flat patterns for industrial fixtures.\n"
        "- Applied GD&T tolerances and validated bracket stress using ANSYS."
    )

    doc.add_heading("Education", level=2)
    doc.add_paragraph("B.E. Mechanical Engineering | Anna University (2020 - 2024) | CGPA: 8.4/10")
    doc.save(str(output_path))


def generate_all(output_dir: Path | None = None) -> list[Path]:
    """Generate all sample PDF and DOCX resumes and return their paths."""
    target_dir = output_dir or SAMPLE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    for item in SAMPLE_RESUMES:
        pdf_path = target_dir / str(item["filename"])
        _write_pdf(pdf_path, item["lines"])  # type: ignore[arg-type]
        created.append(pdf_path)

    docx_path = target_dir / "Arjun_Mehta_Mechanical_DOCX.docx"
    _write_sample_docx(docx_path)
    created.append(docx_path)
    return created


if __name__ == "__main__":
    files = generate_all()
    print(f"Generated {len(files)} sample resumes in {SAMPLE_DIR}:")
    for path in files:
        print(f" - {path.name}")
