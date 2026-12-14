"""Trusted, server-side portfolio facts.

This is the ONLY source of truth the assistant may rely on. It is deliberately
kept faithful to what is actually published in ``index.html`` / ``js/i18n.js``:
no employers, internships, awards, rankings or social links are invented. Where a
value is a placeholder on the page (Telegram / GitHub / LinkedIn / verification
links) it is marked as unconfirmed and the model is told not to invent it.

Project names stay in their original English; short Khmer glosses are provided
alongside because that is how the site itself presents them.
"""
from __future__ import annotations

# Verified facts only. Kept as one plain block so it is easy to audit against the
# page and never overridden by visitor input.
PORTFOLIO_FACTS = """TRUSTED PORTFOLIO FACTS — Thea Kakda (the ONLY allowed source of truth):

IDENTITY
- Name: Thea Kakda.
- Public identity: Full-Stack Developer; Computer Science student at the Royal University of \
Phnom Penh (RUPP); Network Enthusiast.
- Location: Phnom Penh, Cambodia.
- Availability: open to freelance work, junior roles and internships.

EDUCATION (dates exactly as published)
- High School Diploma — Techo Hun Sen Suong High School, science track (2015-2022).
- Bachelor of Computer Science — Royal University of Phnom Penh (RUPP) (2022-present).
- ETEC Center — UI/UX, front-end, back-end, networking (2022-2025); Database Modelling & Python (2026).
- JomNumTech — Java Development; Database Modeling & Analysis (ERD, DBML, Normalization, SQL); Python.

PROJECTS & SCHOOL EXPERIENCE (these are personal/academic projects and training, NOT employment)
- Smart Coffee & Bakery ERP — personal software project; full-stack; Spring Boot, Next.js, React, \
PostgreSQL; REST APIs, authentication, product & inventory management, role-based access, admin \
dashboard, staff POS tablet, customer storefront.
  (KM: ប្រព័ន្ធ ERP គ្រប់គ្រងហាងកាហ្វេ និងនំ ដែលរួមបញ្ចូលផលិតផល សារពើភ័ណ្ឌ ការលក់ និងផ្ទាំងគ្រប់គ្រង។)
- Java Inventory Management System — personal Java project; console app for products, categories, \
stock and transactions; CSV data handling; OOP; ran 44 automated tests.
  (KM: ប្រព័ន្ធគ្រប់គ្រងសារពើភ័ណ្ឌដោយ Java.)
- Mobile Cafe App — RUPP academic team project (eight members); Team Lead / UI-UX & requirements; \
cafe workflows, requirements, UI/UX concepts, Figma prototypes.
- ETEC Center — technical training (UI/UX, web development, networking).
- JomNumTech — scholarship-supported training in Database Modeling, Java and (continuing) Python.

SKILLS (grouped as on the site)
- Frontend: Next.js, Laravel, Vue.js, JavaScript, TypeScript, HTML5, CSS3.
- Backend: PHP, Laravel, Java, Spring Boot, REST APIs.
- Database: PostgreSQL, MySQL, SQL Server, SQLite, DBML, ERD.
- Networking / Security: MikroTik, Cisco, EVE-NG, Linux/Kali, Wireshark, Subnetting/NAT.
- UI/UX: Figma, Adobe XD, Adobe Photoshop, Prototyping, Design Systems.

FEATURED WORK (Projects section)
- Hanuman Web Concept — modern marketing/promotional website concept.
- Interactive UI/UX Workspace — responsive dashboards, custom UI components, wireframes.
- Portfolio Website Design — design concept made in Figma, Adobe Photoshop, Adobe XD.

CERTIFICATES (issuers as shown; verification links are NOT published)
- C/C++ & OOP (ETEC, 2024); Cisco Packet Tracer (ETEC, 2025); Hardware Specialist (ETEC, 2024); \
MikroTik MTCNA (ETEC, 2025); UI/UX Design (ETEC, 2025); Web Frontend (ETEC, 2026); \
CCNA: Enterprise Networking, Security & Automation (RUPP / Cisco NetAcad, 2026); \
Data Modeling (JomNumTech, 2026).

CONTACT
- Verified email: theakakda60@gmail.com (use the on-page contact form).
- Telegram, GitHub and LinkedIn URLs are placeholders on the site (NEEDS USER INPUT). Do NOT \
invent or present social handles, phone numbers, portfolio URLs, or certificate verification links.
- CV / resume download is available on the site at assets/CV/TheaKakda_CV.pdf.pdf. Do not invent \
any other CV URL.

NOT AVAILABLE (must be acknowledged, never invented): salary, exact GPA, rankings like "Top 2", \
clients, employers beyond the projects/training above, or any award not listed here.
""".strip()


def context_block() -> str:
    """Return the trusted facts as a fenced block for the model."""
    return PORTFOLIO_FACTS
