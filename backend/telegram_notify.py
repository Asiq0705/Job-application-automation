import os
import re
import json
import urllib.request
import urllib.error
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def send_message(message):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")

    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Telegram token missing or invalid")

    if not re.fullmatch(r"[1-9]\d*", chat_id):
        raise SystemExit("Telegram Chat ID missing or invalid")

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    request = urllib.request.Request(
        url,
        data=json.dumps({
            "chat_id": chat_id,
            "text": message
        }).encode(),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        opener = urllib.request.build_opener(NoRedirect())

        with opener.open(request, timeout=30) as response:
            result = json.loads(response.read())

        if not result.get("ok"):
            raise SystemExit("Telegram notification rejected")

        print("Telegram notification delivered")

    except urllib.error.HTTPError as error:
        raise SystemExit(f"Telegram API error: HTTP {error.code}")

    except Exception:
        raise SystemExit("Telegram notification failed")


def notify_research():
    status = os.environ.get("RESEARCH_STATUS", "unknown")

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
        return match.group(1) if match else "Unavailable"

    errors = len(re.findall(r"retrieval failed", log))

    if status != "success":
        heading = "❌ Job research failed"
    elif errors:
        heading = "⚠️ Job research partially completed"
    else:
        heading = "✅ Job research completed"

    deferred = count("Deferred candidates")
    if status == "success" and not errors and deferred.isdigit() and int(deferred) > 0:
        heading = "⚠️ Job research completed with deferred candidates"

    waiting = count("Waiting jobs")
    if status == "success" and not errors and waiting.isdigit() and int(waiting) > 0:
        heading = "⚠️ Job research completed; waiting queue retained"

    def field(label):
        match = re.search(r"^" + re.escape(label) + r": ([^\r\n]+)$", log, re.M)
        return match.group(1) if match else "Unavailable"

    storage_state = field("Storage status")
    storage_paused = field("Ingestion paused")
    if storage_state == "critical":
        heading = "🚨 Storage critical — job ingestion paused"
    elif storage_state == "unavailable" and storage_paused == "yes":
        heading = "⚠️ Storage check unavailable — ingestion paused"
    elif storage_state == "warning" and status == "success":
        heading = "⚠️ Storage usage warning — research completed"
    storage_detail = (
        f"\nDatabase: {field('Storage used MB')} MB / 500 MB\n"
        f"Storage usage: {field('Storage usage percent')}%\n"
        f"Storage status: {storage_state}\n"
        f"Ingestion paused: {storage_paused}\n"
        f"Research skipped: {field('Research skipped for storage protection')}\n"
        f"Stored jobs (last check): {count('Storage total jobs')}\n"
        f"24-hour insertions (last check): {count('Storage daily insertions')} / 1000\n"
        f"Storage measurement: {field('Storage measurement')}\n"
        f"Workflow outcome: {status}\n"
    )

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")

    link = f"https://github.com/{repo}/actions/runs/{run_id}"

    message = (
        f"{heading}\n\n"
        f"Priority jobs: {count('Priority jobs found')}\n"
        f"New jobs: {count('New jobs inserted')}\n"
        f"Duplicates: {count('Duplicates skipped')}\n"
        f"Further review: {count('Jobs awaiting further review')}\n"
        f"India candidates: {count('India candidates')}\n"
        f"International candidates: {count('International candidates')}\n"
        f"Location unverified: {count('Unclassified locations')}\n"
        f"Outside preferred India locations: {count('Outside preferred India locations')}\n"
        f"Queued/refreshed this run: {count('Queued or refreshed')}\n"
        f"Waiting jobs (saved): {waiting}\n"
        f"Queue processing failure attempts: {count('Queue processing failures')}\n"
        f"Not confirmed saved: {count('Deferred candidates')}\n"
        f"Source failures: {errors if log else 'Unavailable'}\n\n"
        f"{storage_detail}\nWorkflow details:\n{link}"
    )

    send_message(message)


if __name__ == "__main__":
    notify_research()
