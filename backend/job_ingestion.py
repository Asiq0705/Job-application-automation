import os
import json
import time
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

PILOT_LIMIT = 1000
RUN_BUDGET_SECONDS = 330


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def insert_job(job, key, timeout=20):
    payload = {
        "company": job["company"][:150],
        "job_title": job["job_title"][:180],
        "location": job["location"][:180] or "Not specified",
        "source": job["source"],
        "job_url": job["job_url"],
        "application_url": job["application_url"],
        "job_description": job["job_description"][:3000],
        "match_reason": job["match_reason"][:1000],
        **{field: job.get(field) for field in (
            "location_group", "country", "visa_status", "relocation_status",
            "eligibility_category", "eligibility_notes", "visa_evidence",
            "relocation_evidence"
        )}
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

    with opener.open(request, timeout=timeout) as response:
        result = json.loads(response.read())

    if result not in ("inserted", "duplicate"):
        raise RuntimeError("Unexpected ingestion response")

    return result


def main():
    key = os.environ.get("CAREER_INGEST_KEY")

    if not key:
        raise SystemExit("Ingestion secret missing")

    deadline = time.monotonic() + RUN_BUDGET_SECONDS
    jobs = screen_jobs(collect_jobs())
    excluded = [job for job in jobs if job["location_group"] == "other_india"]
    candidates = [job for job in jobs if job["location_group"] != "other_india"]
    priority = [job for job in candidates if job["eligibility"] == "priority"]
    inserted = duplicates = processed = 0
    print(f"Priority jobs found: {len(priority)}", flush=True)
    print(f"Jobs awaiting further review: {len(candidates) - len(priority)}", flush=True)
    print(f"Outside preferred India locations: {len(excluded)}", flush=True)
    print(f"India candidates: {sum(j['location_group'] in ('chennai','bengaluru','kerala') for j in candidates)}", flush=True)
    print(f"International candidates: {sum(j['location_group'] == 'abroad' for j in candidates)}", flush=True)
    print(f"Unclassified locations: {sum(j['location_group'] == 'unknown' for j in candidates)}", flush=True)
    failure = None
    stop_reason = None
    for job in candidates:
        remaining = deadline - time.monotonic()
        if inserted >= PILOT_LIMIT or remaining < 5:
            stop_reason = "Insertion or execution budget reached"
            break
        try:
            result = insert_job(job, key, timeout=min(20,remaining))
            processed += 1
            if result == "inserted":
                inserted += 1
            else:
                duplicates += 1
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read(4096))
            except Exception:
                body = {}
            if isinstance(body, dict) and body.get("message") == "Daily ingestion limit reached":
                stop_reason = "Database rolling 24-hour ingestion limit reached"
                break
            failure = f"HTTP {error.code}"
            break
        except (urllib.error.URLError, OSError, ValueError, RuntimeError):
            failure = "request failed"
            break
    deferred = len(candidates) - processed
    print("\n--- INGESTION SUMMARY ---")
    print(f"New jobs inserted: {inserted}")
    print(f"Duplicates skipped: {duplicates}")
    print(f"Deferred candidates: {deferred}")
    if stop_reason:
        print(stop_reason)
    if deferred:
        print("Deferred candidates were not stored; next run rediscovery is best effort.")
    print("No applications submitted.")
    if failure:
        raise SystemExit("Ingestion stopped: " + failure)


if __name__ == "__main__":
    main()
