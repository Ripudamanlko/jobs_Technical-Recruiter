"""
Generate a recruiter-focused prompt from BLS occupation data.

This script creates `technical_recruiter_prompt.md`, a compact briefing that
helps a technical recruiter identify roles with strong hiring potential.

Usage:
    uv run python make_technical_recruiter_prompt.py
    uv run python make_technical_recruiter_prompt.py --top 40
"""

import argparse
import csv
import json
import math
import re


def fmt_pay(pay):
    return "?" if pay is None else f"${pay:,}"


def fmt_jobs(jobs):
    if jobs is None:
        return "?"
    if jobs >= 1_000_000:
        return f"{jobs / 1e6:.1f}M"
    if jobs >= 1_000:
        return f"{jobs / 1e3:.0f}K"
    return str(jobs)


def clamp01(v):
    return max(0.0, min(1.0, v))


def keyword_score(title):
    """Heuristic for technical recruiting relevance based on title keywords."""
    t = title.lower()
    strong = [
        "software", "data", "information security", "cyber", "network", "systems", "cloud",
        "developer", "engineer", "architect", "scientist", "devops",
        "machine learning", "ai", "analytics", "database",
    ]
    medium = [
        "manager", "specialist", "analyst", "technician", "support",
        "quality", "product", "project", "ux", "ui",
    ]

    s = 0.0
    padded = f" {re.sub(r'[^a-z0-9]+', ' ', t)} "

    for kw in strong:
        if f" {kw} " in padded:
            s += 0.17
    for kw in medium:
        if f" {kw} " in padded:
            s += 0.08
    return clamp01(s)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=30, help="Rows to include")
    args = parser.parse_args()

    with open("occupations.json") as f:
        occupations = {o["slug"]: o for o in json.load(f)}

    with open("occupations.csv") as f:
        rows = {r["slug"]: r for r in csv.DictReader(f)}

    with open("scores.json") as f:
        scores = {s["slug"]: s for s in json.load(f)}

    # Build joined records and capture maxima for normalization.
    records = []
    max_jobs = 1
    max_pay = 1
    for slug, occ in occupations.items():
        row = rows.get(slug, {})
        score = scores.get(slug, {})
        jobs = int(row["num_jobs_2024"]) if row.get("num_jobs_2024") else None
        pay = int(row["median_pay_annual"]) if row.get("median_pay_annual") else None
        outlook = int(row["outlook_pct"]) if row.get("outlook_pct") else None
        exposure = score.get("exposure")

        if jobs:
            max_jobs = max(max_jobs, jobs)
        if pay:
            max_pay = max(max_pay, pay)

        records.append({
            "slug": slug,
            "title": occ["title"],
            "education": row.get("entry_education", ""),
            "jobs": jobs,
            "pay": pay,
            "outlook": outlook,
            "exposure": exposure,
            "url": occ.get("url", ""),
        })

    # Recruiter Opportunity Score: demand + compensation + domain fit + resilience.
    for r in records:
        jobs_component = math.log1p(r["jobs"] or 0) / math.log1p(max_jobs)
        pay_component = (r["pay"] or 0) / max_pay
        outlook_component = clamp01(((r["outlook"] or 0) + 5) / 20)
        fit_component = keyword_score(r["title"])
        resilience_component = clamp01((10 - (r["exposure"] or 5)) / 10)

        r["recruiter_score"] = round(
            10
            * (
                0.32 * jobs_component
                + 0.22 * pay_component
                + 0.18 * outlook_component
                + 0.20 * fit_component
                + 0.08 * resilience_component
            ),
            1,
        )

    # Filter to roles most likely relevant to technical recruiting.
    filtered = [r for r in records if keyword_score(r["title"]) >= 0.08]
    filtered.sort(key=lambda r: (-(r["recruiter_score"]), -(r["jobs"] or 0), r["title"]))

    top = filtered[: args.top]

    lines = [
        "# Technical Recruiter Job Market Brief",
        "",
        "This file is tailored for technical recruiting workflows.",
        "It prioritizes occupations with strong hiring demand signals, market scale, compensation, and technical-role relevance.",
        "",
        "## How the Recruiter Opportunity Score works",
        "",
        "Score (0-10) combines:",
        "- Employment scale (32%)",
        "- Median pay (22%)",
        "- BLS growth outlook (18%)",
        "- Technical-title keyword fit (20%)",
        "- Lower AI exposure / higher role resilience (8%)",
        "",
        "Use this as a prioritization aid, not an absolute ranking.",
        "",
        f"## Top {len(top)} target occupations",
        "",
        "| # | Occupation | Recruiter score | Jobs | Pay | Growth | AI exposure | Education |",
        "|---|------------|-----------------|------|-----|--------|-------------|-----------|",
    ]

    for i, r in enumerate(top, 1):
        growth = "?" if r["outlook"] is None else f"{r['outlook']:+d}%"
        exposure = "?" if r["exposure"] is None else f"{r['exposure']}/10"
        lines.append(
            f"| {i} | {r['title']} | {r['recruiter_score']:.1f} | "
            f"{fmt_jobs(r['jobs'])} | {fmt_pay(r['pay'])} | {growth} | {exposure} | {r['education'] or '?'} |"
        )

    lines.extend([
        "",
        "## Suggested recruiter prompts",
        "",
        "Copy these into your LLM with the table above:",
        "",
        "1. Build a 90-day sourcing plan for the top 10 roles, including channels, outreach templates, and calibrated salary bands.",
        "2. Segment this list into high-volume hiring vs. high-scarcity hiring and recommend KPI targets for each segment.",
        "3. For each role, generate a boolean search string and a short scorecard for technical screening.",
    ])

    out = "\n".join(lines)
    with open("technical_recruiter_prompt.md", "w") as f:
        f.write(out)

    print(f"Wrote technical_recruiter_prompt.md ({len(out):,} chars)")


if __name__ == "__main__":
    main()
