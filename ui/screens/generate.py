"""The resume generator screen: profile form, then the generated resume."""

import streamlit as st

from ui.api_client import ApiClient, ApiError
from ui import theme
from ui.components import bullet_list, chips, lines_to_list, show_error

MIN_JOB_DESCRIPTION = 50

SAMPLE = {
    "name": "Kiran Paritala",
    "email": "kiran@example.com",
    "phone": "9999999999",
    "skills": "Python\nFastAPI\nPostgreSQL\nDocker\nSQL",
    "experience": (
        "Software Engineer at Acme Technologies, 2024 to 2026, built REST APIs "
        "serving 12 endpoints for billing\n"
        "Intern at Globex Systems, 2023 to 2024, wrote data cleaning scripts in Python"
    ),
    "education": "B.Tech Computer Science, Anna University, 2024",
    "projects": "HireReady, a multi-agent resume and job-fit copilot",
    "certifications": "AWS Cloud Practitioner, 2025",
    "job_description": (
        "We are hiring a backend engineer with strong Python and FastAPI skills. "
        "Experience with Docker, PostgreSQL and CI/CD pipelines is required. "
        "The role involves building and deploying REST APIs for enterprise clients."
    ),
}


def load_sample() -> None:
    for field, value in SAMPLE.items():
        st.session_state[field] = value


def collect_profile() -> dict:
    return {
        "name": st.session_state.get("name", "").strip(),
        "email": st.session_state.get("email", "").strip(),
        "phone": st.session_state.get("phone", "").strip() or None,
        "skills": lines_to_list(st.session_state.get("skills", "")),
        "experience": lines_to_list(st.session_state.get("experience", "")),
        "education": lines_to_list(st.session_state.get("education", "")),
        "projects": lines_to_list(st.session_state.get("projects", "")),
        "certifications": lines_to_list(st.session_state.get("certifications", "")),
    }


def validate(profile: dict, job_description: str) -> list[str]:
    """Catches the obvious mistakes here, so a wrong form costs no model call."""
    problems = []
    if not profile["name"]:
        problems.append("Name is required.")
    if "@" not in profile["email"]:
        problems.append("A valid email address is required.")
    if not profile["skills"]:
        problems.append("Add at least one skill, one per line.")
    if len(job_description.strip()) < MIN_JOB_DESCRIPTION:
        problems.append(
            f"The job description needs at least {MIN_JOB_DESCRIPTION} characters."
        )
    return problems


def render(client: ApiClient) -> None:
    st.subheader("Generate a tailored resume")
    st.button("Load sample profile", on_click=load_sample)

    with st.form("profile_form"):
        left, middle, right = st.columns(3)
        left.text_input("Name", key="name")
        middle.text_input("Email", key="email")
        right.text_input("Phone", key="phone")

        first, second = st.columns(2)
        first.text_area("Skills, one per line", key="skills", height=140)
        second.text_area("Experience, one per line", key="experience", height=140)
        first.text_area("Education, one per line", key="education", height=100)
        second.text_area("Projects, one per line", key="projects", height=100)
        st.text_area("Certifications, one per line", key="certifications", height=80)
        st.text_area("Job description", key="job_description", height=180)

        submitted = st.form_submit_button("Generate resume", type="primary")

    if submitted:
        _submit(client)

    if st.session_state.get("generate_result"):
        render_result(st.session_state["generate_result"])


def _submit(client: ApiClient) -> None:
    profile = collect_profile()
    job_description = st.session_state.get("job_description", "")
    problems = validate(profile, job_description)
    if problems:
        for problem in problems:
            st.warning(problem)
        return

    with st.spinner("Running four agents, this takes about 15 seconds"):
        try:
            st.session_state["generate_result"] = client.generate_resume(
                profile, job_description
            )
        except ApiError as error:
            st.session_state.pop("generate_result", None)
            show_error(error)


def render_result(result: dict) -> None:
    resume = result.get("resume", {})
    ats = result.get("ats", {})
    review = result.get("review", {})
    timings = result.get("timings_ms", {})

    st.divider()
    score = int(ats.get("ats_score", 0))
    rewrites = result.get("rewrite_count", 0)
    theme.cards(
        [
            ("ATS score", f"{score} / 100", "keyword and format match"),
            (
                "Review score",
                f"{review.get('professionalism_score', 0)} / 10",
                "enterprise tone and structure",
            ),
            ("Rewrites", str(rewrites), "one is normal, two means trouble"),
            (
                "Total time",
                f"{sum(timings.values()) / 1000:.1f} s",
                "all four agents",
            ),
        ]
    )
    theme.score_bar(score)

    if result.get("review_passed"):
        st.success("Review passed. No unsupported claims found.")
    else:
        st.warning("Returned with warnings, see below.")

    st.markdown("### Professional summary")
    st.write(resume.get("professional_summary", ""))

    st.markdown("### Experience")
    bullet_list(resume.get("experience_bullets", []))

    st.markdown("### Skills")
    st.write(", ".join(resume.get("skills_section", [])))

    st.markdown("### Projects")
    bullet_list(resume.get("project_descriptions", []))

    warnings = result.get("warnings", [])
    if warnings:
        st.markdown("### Warnings")
        for warning in warnings:
            st.warning(warning)

    with st.expander("ATS detail"):
        chips("Matched keywords", ats.get("matched_keywords", []), "blue")
        chips("Missing keywords", ats.get("missing_keywords", []), "yellow")
        chips("Formatting suggestions", ats.get("formatting_suggestions", []))
        st.write(ats.get("role_alignment", ""))

    with st.expander("Run detail: agents, timings and tokens"):
        usage = result.get("usage", {})
        rows = [
            {
                "step": step,
                "time_ms": timings.get(step, 0),
                "input_tokens": usage.get(step, {}).get("input_tokens", 0),
                "output_tokens": usage.get(step, {}).get("output_tokens", 0),
            }
            for step in timings
        ]
        st.table(rows)
        st.caption(f"Request id: {result.get('request_id', '-')}")
