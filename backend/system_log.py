import os
import re
import json
import urllib.request
import urllib.error
from pathlib import Path

API_URL = (
    "https://akyvmnkosigyadculsus.supabase.co"
    "/rest/v1/rpc/career_record_log"
)

PUBLISHABLE_KEY = (
    "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o"
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    key = os.environ.get("CAREER_INGEST_KEY", "")

    if not key:
        raise SystemExit("Logging credential missing")

    log_file = Path(
        os.environ.get("RUNNER_TEMP", ".")
    ) / "career-research.log"

    log = ""

    if log_file.exists():
        log = log_file.read_text(
            encoding="utf-8",
            errors="replace"
        )

    def count(label):
        match = re.search(
            re.escape(label) + r":\s*(\d+)",
            log
        )
        return int(match.group(1)) if match else None

    failures = len(re.findall(r"retrieval failed", log))

    outcome = os.environ.get("RESEARCH_STATUS", "unknown")

    if outcome != "success":
        status = "failed"
    elif failures:
        status = "partial"
    else:
        status = "success"

    inserted = count("New jobs inserted")

    if inserted is None:
        inserted = count("Successfully inserted before error")

    payload = {
        "status": status,
        "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
        "priority": count("Priority jobs found"),
        "inserted": inserted,
        "duplicates": count("Duplicates skipped"),
        "review": count("Jobs awaiting further review"),
        "source_failures": failures if log else None
    }

    request = urllib.request.Request(
        API_URL,
        data=json.dumps({
            "p_log": payload
        }).encode(),
        headers={
            "apikey": PUBLISHABLE_KEY,
            "x-career-ingest-key": key,
            "Content-Type": "application/json"
        },
        method="POST"
    )

    try:
        opener = urllib.request.build_opener(NoRedirect())

        with opener.open(request, timeout=30) as response:
            result = json.loads(response.read())

        if result not in ("logged", "duplicate"):
            raise SystemExit("Unexpected logging response")

        print("System log:", result)

    except urllib.error.HTTPError as error:
        raise SystemExit(f"Logging API error: HTTP {error.code}")

    except Exception:
        raise SystemExit("System logging failed")


if __name__ == "__main__":
    main()
