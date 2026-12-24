"""Deterministic check that the draft invents nothing.

Plain Python, no model call, so it costs nothing and gives the same answer
every time. It reports what is not supported by the candidate's own profile.

Two checks today:
  A. every entry in skills_section must appear in the profile
  B. every number in the draft must appear in the profile or the analysis

Check C, that capitalised names in the bullets must appear in the profile, is
deferred to Phase 8: "REST", "API" and sentence starts make it noisy.
"""

import re

from app.agents.models import ProfileAnalysis, ProfileInput, ResumeDraft

MAX_FINDINGS = 5

# Below three characters a skill cannot be judged: "R" and "Go" appear inside
# ordinary words, so checking them would raise false alarms.
MIN_SKILL_CHARS = 3

NUMBER_WORDS: dict[str, float] = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000,
}
# "one" is left out on purpose: "one of the leading platforms" is not a claim.

DIGITS = re.compile(r"\d+(?:\.\d+)?")
WORD = re.compile(r"[a-z]+")

# "three years", "2+ years", "over 5 years of experience".
YEARS_CLAIM = re.compile(
    r"\b(\d+(?:\.\d+)?|[a-z]+)\s*\+?\s*years?\b", re.IGNORECASE
)
# How far a rounded claim may sit from the analysed figure. 2.4 years written
# as "two years" is fair; "three years" is not.
YEARS_TOLERANCE = 0.5


def squash(text: str) -> str:
    """Lowercases and drops everything that is not a letter or a digit."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def profile_text(profile: ProfileInput) -> str:
    """Everything the candidate stated, as one block. Contact details excluded."""
    parts = (
        profile.skills
        + profile.experience
        + profile.education
        + profile.projects
        + profile.certifications
    )
    return " ".join(parts)


def draft_sections(draft: ResumeDraft) -> dict[str, str]:
    return {
        "professional_summary": draft.professional_summary,
        "experience_bullets": " ".join(draft.experience_bullets),
        "project_descriptions": " ".join(draft.project_descriptions),
    }


def numbers_in(text: str) -> list[tuple[str, float]]:
    """Every number in the text, as written and as a value."""
    found = [(match.group(0), float(match.group(0))) for match in DIGITS.finditer(text)]
    for match in WORD.finditer(text.lower()):
        value = NUMBER_WORDS.get(match.group(0))
        if value is not None:
            found.append((match.group(0), value))
    return found


def check_skills(draft: ResumeDraft, profile: ProfileInput) -> list[str]:
    """Check A: a skill on the resume must be one the candidate claimed."""
    supported = squash(profile_text(profile))
    findings = []
    for skill in draft.skills_section:
        squashed = squash(skill)
        if len(squashed) < MIN_SKILL_CHARS:
            continue
        # A prefix match accepts "Postgres" against "PostgreSQL".
        if squashed in supported:
            continue
        findings.append(
            f"skills_section lists '{skill}', which is not in the candidate's profile"
        )
    return findings


def check_numbers(
    draft: ResumeDraft, profile: ProfileInput, analysis: ProfileAnalysis | None
) -> list[str]:
    """Check B: a number on the resume must come from the profile or the analysis."""
    allowed = {value for _, value in numbers_in(profile_text(profile))}
    if analysis is not None:
        allowed.add(float(analysis.years_experience))

    findings = []
    for field, text in draft_sections(draft).items():
        # Years claims belong to check_years, which judges them more strictly.
        text = YEARS_CLAIM.sub(" ", text)
        for written, value in numbers_in(text):
            if value in allowed:
                continue
            findings.append(
                f"{field} states '{written}', a number that is not supported "
                "by the candidate's profile"
            )
    return findings


def check_years(draft: ResumeDraft, analysis: ProfileAnalysis | None) -> list[str]:
    """A years-of-experience claim is judged against the Analyzer's figure.

    Checked separately because the general number check is too forgiving here:
    a profile mentioning "5 TB" would otherwise support "five years".
    """
    if analysis is None:
        return []

    findings = []
    for field, text in draft_sections(draft).items():
        for match in YEARS_CLAIM.finditer(text):
            written = match.group(1)
            value = (
                float(written)
                if written.replace(".", "", 1).isdigit()
                else NUMBER_WORDS.get(written.lower())
            )
            if value is None:
                continue
            if abs(value - analysis.years_experience) <= YEARS_TOLERANCE:
                continue
            findings.append(
                f"{field} claims '{match.group(0).strip()}', but the analysis "
                f"reports {analysis.years_experience} years of experience"
            )
    return findings


def check_draft(
    draft: ResumeDraft, profile: ProfileInput, analysis: ProfileAnalysis | None = None
) -> list[str]:
    """Returns the unsupported claims found in the draft, at most MAX_FINDINGS."""
    findings = (
        check_skills(draft, profile)
        + check_years(draft, analysis)
        + check_numbers(draft, profile, analysis)
    )
    unique = list(dict.fromkeys(findings))
    return unique[:MAX_FINDINGS]
