import re
from job_research import collect_jobs
from job_region import classify_job

GCC = {"United Arab Emirates", "Saudi Arabia", "Qatar", "Oman", "Bahrain", "Kuwait"}

EARLY_CAREER = re.compile(
    r"\b(graduate|junior|trainee|intern|internship|"
    r"entry.level|engineer\s+i|engineer\s+1|associate)\b",
    re.I
)

EXCLUDED_TITLE = re.compile(
    r"\b(supervisor|mid.level|senior|principal|"
    r"manager|director|head|chief|staff|lead)\b",
    re.I
)

HIGHER_EXPERIENCE = re.compile(
    r"\b(?:[3-9]|[1-9][0-9])"
    r"(?:\s*[-–]\s*\d+)?\s*\+?\s*years?"
    r"(?:\s+of)?\s+"
    r"(?:relevant\s+|professional\s+|work\s+)?experience",
    re.I
)

LOW_EXPERIENCE = re.compile(
    r"\b(?:0\s*[-–]\s*2|0\s*[-–]\s*1|"
    r"1\s*[-–]\s*2|1|2)\s*\+?\s*years?"
    r"(?:\s+of)?\s+"
    r"(?:relevant\s+|professional\s+)?experience",
    re.I
)

ADVANCED_DEGREE = re.compile(
    r"\b(master'?s|m\.?sc\.?|m\.?tech\.?|"
    r"ph\.?d\.?|doctorate)\b",
    re.I
)

WORK_AUTHORIZATION = re.compile(
    r"citizenship|citizen|permanent resident|"
    r"security clearance|ITAR|export control|"
    r"work authorization|right to work|"
    r"visa sponsorship|sponsor.*visa",
    re.I
)

STUDENT_REQUIREMENT = re.compile(
    r"currently enrolled|returning to school|"
    r"currently pursuing|returning to university",
    re.I
)


def assess_job(job):
    title = job["job_title"]
    description = job.get("job_description", "")
    reasons = []

    if EXCLUDED_TITLE.search(title):
        reasons.append("Experienced or supervisory title")

    if HIGHER_EXPERIENCE.search(description):
        reasons.append("Higher experience mentioned")

    if ADVANCED_DEGREE.search(description):
        reasons.append("Advanced degree mentioned")

    if WORK_AUTHORIZATION.search(description):
        reasons.append("Work authorization needs verification")

    if STUDENT_REQUIREMENT.search(description):
        reasons.append("Student enrollment requirement mentioned")

    if not description:
        reasons.append("Job description unavailable")

    early = bool(
        EARLY_CAREER.search(title)
        or LOW_EXPERIENCE.search(description)
    )

    if not early:
        reasons.append("Early-career eligibility unclear")

    job.update(classify_job(job))
    if job["location_group"] == "unknown":
        reasons.append("Location unclear")
    # Experienced titles are retained for review, not removed.
    # An uncertain degree or authorization requirement is not a confirmed restriction.
    if EXCLUDED_TITLE.search(title):
        job["eligibility_category"] = "not_suitable"
        job["eligibility_notes"] += "; Experienced or supervisory title (reviewable)"
    job["eligibility"] = "review" if reasons else "priority"

    job["match_reason"] = (
        "; ".join(reasons)
        if reasons
        else "Potential early-career engineering match. "
             "Degree and work authorization still unverified."
    )

    return job


def screen_jobs(jobs):
    assessed = [assess_job(job) for job in jobs]

    assessed.sort(
        key=lambda job: (
            job["eligibility_category"] == "not_suitable",
            job["eligibility"] != "priority",
            job["location_group"] == "unknown",
            0 if job["location_group"] in {"chennai", "bengaluru", "kerala"} else
            1 if job["country"] in GCC else 2,
            bool(re.search(r"\bintern(ship)?\b",
                           job["job_title"], re.I)),
            job["company"]
        )
    )

    return assessed


if __name__ == "__main__":
    results = screen_jobs(collect_jobs())

    priority = [
        job for job in results
        if job["eligibility"] == "priority"
    ]

    review = [
        job for job in results
        if job["eligibility"] == "review"
    ]

    print("\n--- PRIORITY OPPORTUNITIES ---")

    for job in priority:
        print(
            f"{job['company']} | "
            f"{job['job_title']} | "
            f"{job['location']}"
        )

    print("\n--- SCREENING SUMMARY ---")
    print(f"Total matches: {len(results)}")
    print(f"Priority opportunities: {len(priority)}")
    print(f"Needs further review: {len(review)}")
    print("Read-only mode: no database changes.")
