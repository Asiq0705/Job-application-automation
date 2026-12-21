"""Stage jobs durably, then process the queue with the existing ingestion RPC."""
import json
import math
import os
import re
import time
import urllib.error
import urllib.request

from job_research import collect_jobs
from job_eligibility import screen_jobs

API_ROOT = "https://akyvmnkosigyadculsus.supabase.co/rest/v1/rpc/"
PUBLISHABLE_KEY = "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o"
BATCH_SIZE = 25
PILOT_LIMIT = 1000
RUN_BUDGET_SECONDS = 330


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ApiFailure(Exception):
    pass


def request_rpc(endpoint, payload, key, timeout):
    if endpoint not in {"career_queue_jobs", "career_process_queue", "career_storage_health"}:
        raise ApiFailure("Unknown endpoint")
    headers = {"apikey": PUBLISHABLE_KEY, "Content-Type": "application/json"}
    if key is not None:
        headers["x-career-ingest-key"] = key
    request = urllib.request.Request(
        API_ROOT + endpoint,
        data=json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        headers=headers, method="POST",
    )
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        data = response.read(16385)
    if len(data) > 16384:
        raise ApiFailure("Unexpected response size")
    return json.loads(data)


def verify_queue_api(timeout):
    # Safe empty/invalid-size requests; the DB should reject before any mutation.
    for endpoint, payload in (
        ("career_queue_jobs", {"p_jobs": []}),
        ("career_process_queue", {"p_limit": 0}),
        ("career_storage_health", {}),
    ):
        for invalid_key in (None, "0" * 64):
            try:
                request_rpc(endpoint, payload, invalid_key, timeout())
            except urllib.error.HTTPError as error:
                try:
                    body = json.loads(error.read(4096))
                except Exception:
                    body = {}
                if (error.code in (401, 403) and isinstance(body, dict)
                        and body.get("code") == "42501"
                        and body.get("message") == "Unauthorized ingestion request"):
                    continue
                raise ApiFailure("Queue authorization check returned unexpected rejection") from None
            raise ApiFailure("Queue authorization check unexpectedly accepted request")
    print("Queue and storage API HTTP authorization tests: 6 passed", flush=True)


def job_payload(job):
    return {
        "company": job["company"][:150],
        "job_title": job["job_title"][:180],
        "location": job["location"][:180] or "Not specified",
        "source": job["source"][:200],
        "job_url": job["job_url"],
        "application_url": job["application_url"][:2048],
        "job_description": (
    job["job_description"]
    .encode("utf-8")[:12000]
    .decode("utf-8", errors="ignore")
),
        "match_reason": job["match_reason"][:1000],
        **{field: job.get(field) for field in (
            "location_group", "country", "visa_status", "relocation_status",
            "eligibility_category", "eligibility_notes", "visa_evidence",
            "relocation_evidence"
        )}
    }


def nonnegative_int(data, field):
    value = data.get(field)
    if type(value) is not int or value < 0:
        raise ApiFailure("Unexpected " + field + " response")
    return value


def stage_batch(batch, key, timeout):
    result = request_rpc("career_queue_jobs", {"p_jobs": batch}, key, timeout)
    if not isinstance(result, dict):
        raise ApiFailure("Unexpected queue response")
    queued = nonnegative_int(result, "queued_or_refreshed")
    duplicates = nonnegative_int(result, "duplicates")
    waiting = nonnegative_int(result, "waiting_jobs")
    if queued + duplicates != len(batch):
        raise ApiFailure("Queue acknowledgement count mismatch")
    return queued, duplicates, waiting


def process_batch(limit, key, timeout):
    result = request_rpc("career_process_queue", {"p_limit": limit}, key, timeout)
    if not isinstance(result, dict):
        raise ApiFailure("Unexpected processing response")
    inserted, duplicated, failed, waiting = (
        nonnegative_int(result, field)
        for field in ("inserted", "duplicates", "failed", "waiting_jobs")
    )
    capped = result.get("daily_limit_reached")
    if type(capped) is not bool or inserted + duplicated + failed > limit:
        raise ApiFailure("Unexpected processing result")
    return inserted, duplicated, failed, waiting, capped


class StoragePause(Exception):
    pass


def storage_health(key, timeout):
    data = request_rpc("career_storage_health", {}, key, timeout)
    if not isinstance(data, dict):
        raise ApiFailure("Unexpected storage response")
    used = nonnegative_int(data, "database_bytes")
    limit = nonnegative_int(data, "database_limit_bytes")
    waiting = nonnegative_int(data, "waiting_jobs")
    jobs = nonnegative_int(data, "total_jobs")
    daily = nonnegative_int(data, "daily_insertions")
    pct = data.get("usage_percent")
    state = data.get("status")
    if (limit != 500000000 or type(pct) not in (int, float)
            or not math.isfinite(pct) or pct < 0
            or abs(pct - used * 100 / limit) > 0.011
            or state != ("critical" if pct >= 85 else "warning" if pct >= 70 else "normal")):
        raise ApiFailure("Unexpected storage monitoring response")
    # Raw bytes and the server's rounded status must both permit writes.
    if used >= limit * 85 // 100:
        state = "critical"
    elif used >= limit * 70 // 100 and state == "normal":
        state = "warning"
    return {"used": used, "limit": limit, "waiting": waiting,
            "jobs": jobs, "daily": daily, "pct": pct, "status": state}


def main():
    key = os.environ.get("CAREER_INGEST_KEY", "")
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise SystemExit("Ingestion secret missing or invalid")

    deadline = time.monotonic() + RUN_BUDGET_SECONDS

    def timeout():
        remaining = deadline - time.monotonic()
        if remaining < 5:
            raise ApiFailure("Execution budget reached")
        return min(20, remaining - 1)

    errors = (urllib.error.URLError, OSError, ValueError, RuntimeError, ApiFailure)
    try:
        verify_queue_api(timeout)
    except errors:
        print("Storage status: unavailable", flush=True)
        print("Ingestion paused: yes", flush=True)
        raise SystemExit("API HTTP authorization tests failed; no authorized requests made") from None

    failure = False
    paused = False
    monitor_failed = False
    health = None
    waiting = None
    jobs = []
    candidates = []
    stop_reason = None
    research_skipped = False

    def check_storage():
        nonlocal health, waiting, monitor_failed, paused, stop_reason
        try:
            health = storage_health(key, timeout())
            waiting = health["waiting"]
        except errors:
            monitor_failed = True
            paused = True
            stop_reason = "Storage check unavailable; ingestion suspended"
            raise ApiFailure("Storage check unavailable") from None
        if health["status"] == "critical":
            paused = True
            stop_reason = "85 percent storage threshold reached; ingestion suspended"
            raise StoragePause(stop_reason)

    try:
        check_storage()
    except StoragePause:
        research_skipped = True
    except ApiFailure:
        failure = research_skipped = True

    if not research_skipped:
        try:
            jobs = screen_jobs(collect_jobs())
        except Exception:
            print("Job research retrieval failed; processing existing queue", flush=True)
            failure = True

    excluded = [j for j in jobs if j["location_group"] == "other_india"]
    candidates = [j for j in jobs if j["location_group"] != "other_india"]
    priority = sum(j["eligibility"] == "priority" for j in candidates)
    print(f"Research skipped for storage protection: {'yes' if research_skipped else 'no'}", flush=True)
    print(f"Priority jobs found: {priority}", flush=True)
    print(f"Jobs awaiting further review: {len(candidates) - priority}", flush=True)
    print(f"Outside preferred India locations: {len(excluded)}", flush=True)
    print(f"India candidates: {sum(j['location_group'] in ('chennai','bengaluru','kerala') for j in candidates)}", flush=True)
    print(f"International candidates: {sum(j['location_group'] == 'abroad' for j in candidates)}", flush=True)
    print(f"Unclassified locations: {sum(j['location_group'] == 'unknown' for j in candidates)}", flush=True)

    acknowledged = staged = inserted = duplicates = failed = 0

    # Check the storage budget before every write batch.
    if not paused:
        for start in range(0, len(candidates), BATCH_SIZE):
            try:
                check_storage()
                batch = [job_payload(j) for j in candidates[start:start + BATCH_SIZE]]
                q, d, waiting = stage_batch(batch, key, timeout())
                acknowledged += len(batch)
                staged += q
                duplicates += d
            except StoragePause:
                break
            except errors + (KeyError, TypeError):
                print("Queue staging stopped; one or more candidates not confirmed saved", flush=True)
                waiting = None
                failure = True
                break

    processed_once = False
    while not paused and inserted < PILOT_LIMIT:
        if deadline - time.monotonic() < 5:
            stop_reason = "Execution budget reached"
            break
        if waiting == 0 and processed_once:
            break
        try:
            check_storage()
            limit = min(BATCH_SIZE, PILOT_LIMIT - inserted)
            i, d, f, waiting, capped = process_batch(limit, key, timeout())
            processed_once = True
            inserted += i
            duplicates += d
            failed += f
            if capped:
                stop_reason = "Database rolling 24-hour limit reached"
                break
            if waiting == 0:
                break
            if i + d == 0:
                stop_reason = "No further successful queue progress"
                if f == 0:
                    failure = True
                break
        except StoragePause:
            break
        except errors:
            print("Queue processing request failed; check database before retry", flush=True)
            waiting = None
            failure = True
            break
    if inserted >= PILOT_LIMIT:
        stop_reason = "Per-run insertion budget reached"

    # Obtain current totals after the final batch, if there is time.
    final_checked = False
    if not paused and deadline - time.monotonic() >= 5:
        try:
            check_storage()
            final_checked = True
        except StoragePause:
            final_checked = True
        except ApiFailure:
            failure = True

    unconfirmed = len(candidates) - acknowledged
    print("\n--- INGESTION SUMMARY ---")
    print(f"New jobs inserted: {inserted}")
    print(f"Duplicates skipped: {duplicates}")
    print(f"Queued or refreshed: {staged}")
    print(f"Waiting jobs: {waiting if waiting is not None else 'Unavailable'}")
    print(f"Queue processing failures: {failed}")
    print(f"Deferred candidates: {unconfirmed}")
    print(f"Storage status: {'unavailable' if monitor_failed or health is None else health['status']}")
    print(f"Ingestion paused: {'yes' if paused else 'no'}")
    if health is not None:
        print(f"Storage used MB: {health['used'] / 1000000:.2f}")
        print(f"Storage usage percent: {health['pct']:.2f}")
        print(f"Storage total jobs: {health['jobs']}")
        print(f"Storage daily insertions: {health['daily']}")
        print(f"Storage measurement: {'end of run' if final_checked else 'last successful check'}")
    if stop_reason:
        print(stop_reason)
    if unconfirmed:
        print("Some research candidates are not confirmed saved; rediscovery is best effort.")
    print("No applications submitted.")
    if failure or failed or unconfirmed or monitor_failed:
        raise SystemExit("Research or queue work needs review")


if __name__ == "__main__":
    main()
