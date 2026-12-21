import json
import re
import html
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

SOURCES = Path(__file__).with_name("sources.json")

ROLE_PATTERN = re.compile(
    r"\b(propulsion|aerospace|aeronautical|avionics|airworthiness|"
    r"cfd|aerodynamics|simulation|thermal|"
    r"fluid|fluids|mechanical|turbomachinery|turbine|aerothermal|"
    r"structural|structure|structures|stress|cae|fea|thermodynamics|flight physics|flight mechanics|heat transfer|powerplant|power plant|combustion|catia|cad)\b",
    re.IGNORECASE
)

SENIOR_PATTERN = re.compile(
    r"\b(senior|sr|principal|staff|lead|"
    r"manager|director|head|chief|ii|iii|iv|v)\b",
    re.IGNORECASE
)

EARLY_CAREER = re.compile(
    r"\b(intern|internship|graduate|junior|"
    r"trainee|entry.level|associate)\b",
    re.IGNORECASE
)


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


def safe_url(value):
    try:
        url = urlsplit(value)
        return (
            url.scheme == "https"
            and bool(url.hostname)
            and not url.username
            and not url.password
        )
    except (TypeError, ValueError):
        return False


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CareerWorkspaceResearch/1.0",
            "Accept": "application/json"
        }
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(20_000_001)

    if len(data) > 20_000_000:
        raise ValueError("Response too large")

    return json.loads(data)


def fetch_jobs(source):
    company = source["company"]
    kind = source["type"]

    if kind == "research_only":
        return []

    board = source["board"]

    if not re.fullmatch(r"[A-Za-z0-9_-]+", board):
        raise ValueError("Invalid board identifier")

    if kind == "greenhouse":
        url = (
            "https://boards-api.greenhouse.io/v1/boards/"
            + board + "/jobs?content=true"
        )

        data = fetch_json(url)

        return [
            {
                "company": company,
                "job_title": clean(job.get("title")),
                "location": clean(
                    (job.get("location") or {}).get("name")
                ),
                "job_url": job.get("absolute_url", ""),
                "application_url": job.get("absolute_url", ""),
                "job_description": clean(job.get("content")),
                "source": "Greenhouse"
            }
            for job in data["jobs"]
        ]

    if kind == "lever":
        url = (
            "https://api.lever.co/v0/postings/"
            + board + "?mode=json"
        )

        data = fetch_json(url)

        return [
            {
                "company": company,
                "job_title": clean(job.get("text")),
                "location": clean(
                    (job.get("categories") or {}).get("location")
                ),
                "job_url": job.get("hostedUrl", ""),
                "application_url": job.get("applyUrl", ""),
                "job_description": clean(
                    job.get("descriptionPlain")
                ),
                "source": "Lever"
            }
            for job in data
        ]

    raise ValueError("Unsupported source type")


def collect_jobs():
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    matches = []
    seen = set()
    successful = 0

    for source in sources:
        company = source["company"]

        if source["type"] == "research_only":
            print(f"Skipped - research only: {company}")
            continue

        try:
            jobs = fetch_jobs(source)
            successful += 1

            print(f"{company}: {len(jobs)} listings retrieved")

            for job in jobs:
                title = job["job_title"]
                url = job["job_url"]

                if not ROLE_PATTERN.search(title):
                    continue

                if not safe_url(url) or url.rstrip("/") in seen:
                    continue

                if not safe_url(job["application_url"]):
                    job["application_url"] = url

                seen.add(url.rstrip("/"))

                if EARLY_CAREER.search(title):
                    job["match_reason"] = (
                        "Relevant field and early-career title. "
                        "Eligibility requires verification."
                    )
                else:
                    job["match_reason"] = (
                        "Relevant engineering field. Experience "
                        "and qualification requirements unverified."
                    )

                matches.append(job)

        except Exception as error:
            print(f"{company}: retrieval failed ({type(error).__name__})")

    if successful == 0:
        raise RuntimeError("No automated sources succeeded")

    matches.sort(
        key=lambda job: (
            not bool(EARLY_CAREER.search(job["job_title"])),
            job["company"],
            job["job_title"]
        )
    )

    return matches


if __name__ == "__main__":
    jobs = collect_jobs()

    print("\n--- JOB RESEARCH RESULTS ---")

    for number, job in enumerate(jobs, 1):
        print(
            f"{number}. {job['job_title']} | "
            f"{job['company']} | {job['location']}"
        )

    print(f"\nPotential matches: {len(jobs)}")
    print("Read-only mode: no database changes.")
