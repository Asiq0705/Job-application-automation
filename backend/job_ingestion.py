import os
import json
import urllib.request
import urllib.error

from job_research import collect_jobs
from job_eligibility import screen_jobs

API_URL = (
    "https://akyvmnkosigyadculsus.supabase.co"
    "/rest/v1/rpc/career_insert_job"
)

PUBLISHABLE_KEY = (
    "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o"
)

PILOT_LIMIT = 200


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def insert_job(job, key):
    payload = {
        "company": job["company"][:150],
        "job_title": job["job_title"][:180],
        "location": job["location"][:180] or "Not specified",
        "source": job["source"],
        "job_url": job["job_url"],
        "application_url": job["application_url"],
        "job_description": job["job_description"][:3000],
        "match_reason": (
            job["match_reason"]
            + " Visa eligibility and graduation cohort unverified."
        )[:500]
    }

    request = urllib.request.Request(
        API_URL,
        data=json.dumps(
            {"p_job": payload},
            ensure_ascii=False
        ).encode("utf-8"),
        headers={
            "apikey": PUBLISHABLE_KEY,
            "x-career-ingest-key": key,
            "Content-Type": "application/json"
        },
        method="POST"
    )

    opener = urllib.request.build_opener(NoRedirect())

    with opener.open(request, timeout=30) as response:
        result = json.loads(response.read())

    if result not in ("inserted", "duplicate"):
        raise RuntimeError("Unexpected ingestion response")

    return result


def main():
    key = os.environ.get("CAREER_INGEST_KEY")

    if not key:
        raise SystemExit("Ingestion secret missing")

    jobs = screen_jobs(collect_jobs())

    priority = [
        job for job in jobs
        if job["eligibility"] == "priority"
    ]

    inserted = 0
    duplicates = 0

    for job in priority[:PILOT_LIMIT]:
        try:
            result = insert_job(job, key)

            if result == "inserted":
                inserted += 1
            else:
                duplicates += 1

        except urllib.error.HTTPError as error:
            print(f"Ingestion stopped: HTTP {error.code}")
            print(f"Successfully inserted before error: {inserted}")
            raise SystemExit(1)

        except (urllib.error.URLError, ValueError, RuntimeError):
            raise SystemExit("Ingestion stopped: request failed")

    print("\n--- INGESTION SUMMARY ---")
    print(f"Priority jobs found: {len(priority)}")
    print(f"New jobs inserted: {inserted}")
    print(f"Duplicates skipped: {duplicates}")
    print(f"Jobs awaiting further review: {len(jobs) - len(priority)}")
    print("No applications submitted.")


if __name__ == "__main__":
    main()
