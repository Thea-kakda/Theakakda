"""Canonical server-side portfolio knowledge loader & lightweight retriever.

Reads facts from the single structured source ``data/portfolio-kb.json`` so the
FastAPI/Gemini backend and the client-side Local Knowledge Mode stay aligned.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any

_LLM_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_LLM_DIR)))
KB_PATH = os.path.join(_REPO_ROOT, "data", "portfolio-kb.json")

_WORD_RE = re.compile(r"[a-z0-9_+#./-]+|[\u1780-\u17ff]+", re.IGNORECASE)


@lru_cache(maxsize=1)
def load_kb() -> dict[str, Any]:
    """Load and cache the canonical structured portfolio knowledge base."""
    with open(KB_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def reload_kb() -> dict[str, Any]:
    """Clear cache and reload ``data/portfolio-kb.json`` (useful in tests)."""
    load_kb.cache_clear()
    return load_kb()


def _format_core_block(kb: dict[str, Any]) -> str:
    profile = kb.get("profile", {})
    education = kb.get("education", [])
    training = kb.get("training", [])
    career = kb.get("career_preferences", {})
    contact = kb.get("contact", {})
    verified_contact = contact.get("verified", {})

    lines: list[str] = [
        "TRUSTED PORTFOLIO FACTS — Thea Kakda (the ONLY allowed source of truth):",
        "",
        "IDENTITY",
        f"- Full Name: {profile.get('full_name', 'Thea Kakda')} (Khmer: {profile.get('khmer_name', 'ធា​​ កក្កដា')})",
        f"- Professional Identity: {profile.get('title', 'Full-Stack Developer & Network Enthusiast')}",
        f"- Location: {profile.get('location', 'Phnom Penh, Cambodia')}",
        f"- Academic Summary: {profile.get('academic_summary', '')}",
        f"- Availability: {', '.join(career.get('open_to', []))}",
        "",
        "EDUCATION (confirmed dates — personal study, NOT employment)",
    ]
    for edu in education:
        status = f" [{edu['status']}]" if edu.get("status") else ""
        lines.append(f"- {edu['degree']} — {edu['institution']} ({edu.get('period', '')}){status}")

    lines.extend(["", "TECHNICAL TRAINING (ETEC Center and JomNumTech Online School are SEPARATE institutions)"])
    for tr in training:
        subjects = ", ".join(tr.get("subjects", []))
        lines.append(f"- {tr['institution']} ({tr.get('period', '')}): {subjects}. {tr.get('notes', '')}")

    lines.extend([
        "",
        "CONTACT & POLICY (strict privacy/verification rules)",
        f"- Verified public email: {verified_contact.get('email', 'theakakda60@gmail.com')} (visitors can also use the on-page Contact form `#contact`).",
        f"- Verified CV download path: {verified_contact.get('cv_download', 'assets/CV/TheaKakda_CV.pdf.pdf')}",
        f"- Verified portfolio URL: {verified_contact.get('portfolio_url', 'https://thea-kakda.github.io/')}",
        "- NEVER share any phone number in responses.",
        "- Unconfirmed social links (main GitHub profile URL, Telegram URL, LinkedIn URL) and conflicting/unverified certificate issue dates & verification URLs must NOT be claimed as verified.",
        "- Only cite individual project links explicitly listed below.",
    ])
    return "\n".join(lines)


def _format_skills_block(kb: dict[str, Any], matched_cats: list[str] | None = None) -> str:
    cats = kb.get("skills", {}).get("categories", {})
    lines = ["SKILLS BY VERIFIED CATEGORY"]
    keys = matched_cats if matched_cats else list(cats.keys())
    for key in keys:
        cat = cats.get(key)
        if not cat:
            continue
        lines.append(f"- {cat['label']}: {', '.join(cat.get('items', []))}")
    return "\n".join(lines)


def _format_project_detail(proj: dict[str, Any]) -> str:
    links = proj.get("links") or {}
    link_str = ", ".join(f"{k}: {v}" for k, v in links.items()) if links else "None published"
    feats = "; ".join(proj.get("features", []))
    stack = ", ".join(proj.get("stack", []))
    period = f" ({proj['period']})" if proj.get("period") else ""
    return (
        f"- {proj['name']}{period} [{proj.get('group', '')}]\n"
        f"  Role: {proj.get('role', '')}\n"
        f"  Purpose: {proj.get('purpose', '')}\n"
        f"  Stack: {stack}\n"
        f"  Features: {feats}\n"
        f"  Status: {proj.get('status', '')}\n"
        f"  Verified Links: {link_str}\n"
        f"  Source: {proj.get('source', '')}"
    )


def _format_certificates_block(kb: dict[str, Any]) -> str:
    certs = kb.get("certificates", {})
    lines = [
        "CERTIFICATES (verification links and some issue dates are UNCONFIRMED — do NOT invent dates or URLs):",
    ]
    for item in certs.get("items", []):
        lines.append(f"- {item['name']} — {item['issuer']} ({item['domain']}): {item['topic']}")
    return "\n".join(lines)


def _score_text(query_lower: str, query_tokens: set[str], keywords: list[str], extra_text: str = "") -> int:
    score = 0
    for kw in keywords:
        kw_l = kw.lower()
        if kw_l in query_lower:
            score += 4 if " " in kw_l else 3
    if extra_text:
        extra_tokens = set(_WORD_RE.findall(extra_text.lower()))
        score += len(query_tokens & extra_tokens)
    return score


def retrieve_context(message: str, history: list[dict[str, str]] | None = None) -> str:
    """Retrieve core facts plus query-relevant detailed knowledge sections."""
    kb = load_kb()
    sections: list[str] = [_format_core_block(kb)]

    # Include last 2 user turns in search text so follow-up questions keep topic focus.
    recent_user_text = ""
    if history:
        user_turns = [t.get("text", "") for t in history if t.get("role") == "user"][-2:]
        recent_user_text = " ".join(user_turns)

    combined = f"{message} {recent_user_text}".strip()
    q_lower = combined.lower()
    q_tokens = set(_WORD_RE.findall(q_lower))

    # --- Projects matching ---
    projects_data = kb.get("projects", {})
    project_items = projects_data.get("items", [])
    scored_projects: list[tuple[int, dict[str, Any]]] = []
    for proj in project_items:
        sc = _score_text(
            q_lower,
            q_tokens,
            proj.get("keywords", []),
            f"{proj.get('name', '')} {' '.join(proj.get('stack', []))} {proj.get('purpose', '')}",
        )
        scored_projects.append((sc, proj))
    scored_projects.sort(key=lambda pair: pair[0], reverse=True)

    wants_projects = any(
        w in q_lower
        for w in ("project", "projects", "work", "portfolio", "demo", "repo", "github", "erp", "pos", "គម្រោង", "ស្នាដៃ")
    )

    top_projects = [p for sc, p in scored_projects if sc >= 3][:4]
    if top_projects:
        sections.append("RELEVANT PROJECTS (matched to query):\n" + "\n".join(_format_project_detail(p) for p in top_projects))
    elif wants_projects:
        sections.append("PROJECTS OVERVIEW:\n" + "\n".join(_format_project_detail(p) for p in project_items))
    else:
        brief = [
            f"- {p['name']} [{p.get('group', '')}]: {', '.join(p.get('stack', []))}"
            for p in project_items
        ]
        sections.append("PROJECT DIRECTORY (overview):\n" + "\n".join(brief))

    # --- Skills matching ---
    sections.append(_format_skills_block(kb))

    # --- Experience & Certificates & Career Preferences ---
    certs_kw = kb.get("certificates", {}).get("keywords", [])
    exp_kw = kb.get("experience", {}).get("keywords", [])
    career_kw = kb.get("career_preferences", {}).get("keywords", [])

    if _score_text(q_lower, q_tokens, certs_kw) > 0 or any(w in q_lower for w in ("all", "everything", "about")):
        sections.append(_format_certificates_block(kb))
    else:
        names = ", ".join(f"{c['name']} ({c['issuer']})" for c in kb.get("certificates", {}).get("items", []))
        sections.append(f"CERTIFICATES SUMMARY (issue dates/verification links unconfirmed): {names}")

    if _score_text(q_lower, q_tokens, exp_kw) > 0:
        sections.append("EXPERIENCE SUMMARY:\n" + kb.get("experience", {}).get("summary", {}).get("en", ""))

    if _score_text(q_lower, q_tokens, career_kw) > 0:
        sections.append("CAREER FIT & IT SUPPORT:\n" + kb.get("career_preferences", {}).get("it_support_fit", {}).get("en", ""))

    # --- Matching FAQs ---
    matched_faqs = []
    for faq in kb.get("faq", []):
        if _score_text(q_lower, q_tokens, faq.get("keywords", [])) > 0:
            matched_faqs.append(f"- {faq.get('en', '')}")
    if matched_faqs:
        sections.append("RELEVANT VERIFIED NOTES:\n" + "\n".join(matched_faqs))

    sections.append(
        "NOT AVAILABLE / DO NOT INVENT: Salary expectations, exact GPA, class rank, unverified certificate dates or URLs, phone number, unconfirmed Telegram/LinkedIn/main-GitHub links, employers beyond personal/academic projects & ETEC/JomNumTech training."
    )
    return "\n\n".join(sections)


def context_block() -> str:
    """Return the full canonical portfolio context block (non-query baseline)."""
    kb = load_kb()
    projects = "\n".join(_format_project_detail(p) for p in kb.get("projects", {}).get("items", []))
    return "\n\n".join([
        _format_core_block(kb),
        _format_skills_block(kb),
        f"PROJECTS:\n{projects}",
        _format_certificates_block(kb),
        "EXPERIENCE SUMMARY:\n" + kb.get("experience", {}).get("summary", {}).get("en", ""),
        "CAREER FIT & IT SUPPORT:\n" + kb.get("career_preferences", {}).get("it_support_fit", {}).get("en", ""),
    ])
