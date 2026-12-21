import json
import re
import html
import urllib.request
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from pathlib import Path
from urllib.parse import urlsplit

SOURCES = Path(__file__).with_name("sources.json")

ROLE_PATTERN = re.compile(
    r"\b(propulsion|aerospace|aeronautical|avionics|airworthiness|"
    r"cfd|aerodynamics|simulation|thermal|"
    r"fluid|fluids|mechanical|turbomachinery|turbine|aerothermal|"
    r"structural|structure|structures|stress|cae|fea|thermodynamics|flight physics|flight mechanics|heat transfer|powerplant|power plant|combustion|catia|cad|manufacturing engineer|manufacturing engineering|airframe|rotordynamics|flight dynamics|hvac|optomechanical|opto-mechanical|aeroacoustics|satellite systems)\b",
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


def fetch_json(url, deadline=None):
    remaining = 15 if deadline is None else deadline - time.monotonic()
    if remaining < 1:
        raise TimeoutError("Research budget reached")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CareerWorkspaceResearch/1.0",
            "Accept": "application/json"
        }
    )

    with urllib.request.urlopen(request, timeout=min(12, remaining)) as response:
        data = response.read(20_000_001)

    if len(data) > 20_000_000:
        raise ValueError("Response too large")

    return json.loads(data)


def fetch_jobs(source, deadline=None):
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

        data = fetch_json(url, deadline)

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

        data = fetch_json(url, deadline)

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

    if kind == "smartrecruiters":
        return fetch_smartrecruiters(source, deadline)

    raise ValueError("Unsupported source type")


COUNTRY_NAMES = {"IN": "India", "AE": "United Arab Emirates", "SA": "Saudi Arabia", "QA": "Qatar", "OM": "Oman", "KW": "Kuwait", "BH": "Bahrain"}


def fetch_smartrecruiters(source, deadline):
    """Read public listings only. Keep partial results and flag incomplete coverage."""
    board = source["board"]
    base = "https://api.smartrecruiters.com/v1/companies/" + board + "/postings"
    listings = []
    failed = False
    completed_pages = 0
    for country in source["countries"]:
        offset = 0
        while True:
            try:
                data = fetch_json(base + "?" + urlencode({"country": country, "limit": 100, "offset": offset}), deadline)
                page = data["content"]
                if not isinstance(page, list):
                    raise ValueError("Invalid postings format")
                completed_pages += 1
            except Exception:
                failed = True
                break
            listings.extend((country, job) for job in page if isinstance(job, dict))
            offset += len(page)
            if not page or offset >= int(data.get("totalFound", offset)):
                break
            if offset >= 1000:
                failed = True
                break
    if not completed_pages:
        raise RuntimeError("No listing pages received")
    output = []
    seen_ids = set()
    # List every matching title first, then enrich with public descriptions.
    for country, listing in listings:
        title = clean(listing.get("name"))
        if not ROLE_PATTERN.search(title):
            continue
        identifier = str(listing.get("id", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier) or identifier in seen_ids:
            continue
        seen_ids.add(identifier)
        loc = listing.get("location") or {}
        parts = [clean(loc.get(k)) for k in ("city", "region")]
        parts += [COUNTRY_NAMES.get(str(loc.get("country") or country).upper(), clean(loc.get("country") or country))]
        location = ", ".join(dict.fromkeys(p for p in parts if p))
        url = "https://jobs.smartrecruiters.com/" + board + "/" + identifier
        output.append({"company": source["company"], "job_title": title, "location": location, "job_url": url, "application_url": url, "job_description": "", "source": "SmartRecruiters", "_id": identifier})
    # Important: prioritize preferred locations and early career for description retrieval.
    output.sort(key=lambda j: (not bool(re.search(r"chennai|bangalore|bengaluru|kerala|kochi|trivandrum|thiruvananthapuram", j["location"], re.I)), not bool(EARLY_CAREER.search(j["job_title"])), j["job_title"]))
    for job in output:
        identifier = job.pop("_id")
        try:
            detail = fetch_json(base + "/" + identifier, deadline)
            sections = (detail.get("jobAd") or {}).get("sections") or {}
            job["job_description"] = clean(" ".join(str((sections.get(k) or {}).get("text") or "") for k in ("jobDescription", "qualifications", "additionalInformation")))
            apply_url = detail.get("applyUrl")
            if safe_url(apply_url):
                job["application_url"] = apply_url
            if not job["job_description"]:
                failed = True
        except Exception:
            failed = True
    if failed:
        print(f"{source['company']}: retrieval failed (partial listing or description coverage; retained available matches)", flush=True)
    return output


def collect_jobs():
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    matches = []
    seen = set()
    successful = 0
    automated = []
    for source in sources:
        if source["type"] == "research_only":
            print(f"Skipped - research only: {source['company']}")
        else:
            automated.append(source)
    deadline = time.monotonic() + 95
    # Independent public boards can be fetched concurrently. The shared deadline
    # reserves time for the existing queue and storage safeguards.
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [(source, pool.submit(fetch_jobs, source, deadline)) for source in automated]
        for source, future in futures:
            company = source["company"]
            try:
                jobs = future.result()
                successful += 1
                print(f"{company}: {len(jobs)} listings retrieved", flush=True)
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
                    job["match_reason"] = "Relevant engineering field. Eligibility requires verification."
                    matches.append(job)
            except Exception as error:
                print(f"{company}: retrieval failed ({type(error).__name__})", flush=True)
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
