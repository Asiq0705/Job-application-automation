import os
import re
import json
import urllib.request
import urllib.error

from pathlib import Path


# ==========================================
# TELEGRAM SECURITY
# ==========================================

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

        }).encode("utf-8"),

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

        raise SystemExit(
            f"Telegram API error: HTTP {error.code}"
        ) from None

    except Exception:

        raise SystemExit(
            "Telegram notification failed"
        ) from None


# ==========================================
# READ WORKFLOW LOGS
# ==========================================

def read_log(filename):

    path = Path(
        os.environ.get("RUNNER_TEMP", ".")
    ) / filename

    try:

        if path.is_file():

            return path.read_text(
                encoding="utf-8",
                errors="replace"
            )

    except OSError:

        return ""

    return ""


def field(log, label):

    matches = re.findall(

        r"^" + re.escape(label) + r": ([^\r\n]+)$",

        log,

        re.M

    )

    if not matches:

        return "Unavailable"

    return matches[-1].strip()[:100]


def count(log, label):

    value = field(log, label)

    if not re.fullmatch(r"\d+", value):

        return "Unavailable"

    return value


# ==========================================
# IDENTIFY SOURCE FAILURES
# ==========================================

def source_failure_details(log):

    failure_lines = [

        line.strip()

        for line in log.splitlines()

        if "retrieval failed" in line

    ]

    details = []

    for line in failure_lines[:8]:

        match = re.match(

            r"^(.+?): retrieval failed(?: \(([^)]+)\))?",

            line

        )

        if match:

            company = match.group(1)[:80]

            reason = (
                match.group(2) or "Unknown error"
            )[:60]

            details.append(
                f"- {company}: {reason}"
            )

        else:

            details.append("- Source requires review")

    if len(failure_lines) > 8:

        details.append(
            f"- {len(failure_lines) - 8} additional failures"
        )

    return len(failure_lines), details


# ==========================================
# CONSOLIDATED CAREER REPORT
# ==========================================

def notify_research():

    status = os.environ.get(
        "RESEARCH_STATUS",
        "unknown"
    )

    research_log = read_log(
        "career-research.log"
    )

    gmail_log = read_log(
        "career-gmail.log"
    )

    def research_count(label):

        return count(research_log, label)

    def research_field(label):

        return field(research_log, label)

    def gmail_count(label):

        return count(gmail_log, label)


    # ======================================
    # SOURCE SUMMARY
    # ======================================

    errors, failed_sources = source_failure_details(
        research_log
    )

    research_only = len(re.findall(

        r"^Skipped - research only:",

        research_log,

        re.M

    ))

    zero_listings = len(re.findall(

        r"^[^\r\n]+: 0 listings retrieved$",

        research_log,

        re.M

    ))


    # ======================================
    # GMAIL PROCESSING STATUS
    # ======================================

    gmail_paused = field(
        gmail_log,
        "Gmail ingestion paused"
    )

    gmail_complete = bool(re.search(

        r"^GMAIL PROCESSING COMPLETED\.$",

        gmail_log,

        re.M

    ))

    if not gmail_log:

        gmail_status = "Unavailable"

    elif gmail_complete and gmail_paused == "yes":

        gmail_status = "Paused by storage protection"

    elif gmail_complete:

        gmail_status = "Completed"

    else:

        gmail_status = "Incomplete or requires review"


    # ======================================
    # STORAGE STATUS
    # ======================================

    storage_state = research_field(
        "Storage status"
    )

    storage_paused = research_field(
        "Ingestion paused"
    )

    waiting = research_count(
        "Waiting jobs"
    )

    deferred = research_count(
        "Deferred candidates"
    )


    # ======================================
    # REPORT HEADING
    # ======================================

    if storage_state == "critical":

        heading = "🚨 Storage critical - ingestion paused"

    elif storage_state == "unavailable" and storage_paused == "yes":

        heading = "⚠️ Storage check unavailable - ingestion paused"

    elif status != "success":

        heading = "❌ Career automation requires review"

    elif errors:

        heading = "⚠️ Job research partially completed"

    elif storage_state == "warning":

        heading = "⚠️ Storage usage warning"

    elif deferred.isdigit() and int(deferred) > 0:

        heading = "⚠️ Research completed with deferred candidates"

    elif waiting.isdigit() and int(waiting) > 0:

        heading = "⚠️ Research completed - queue retained"

    elif gmail_status != "Completed":

        heading = "⚠️ Gmail processing requires review"

    else:

        heading = "✅ Job research completed"


    # ======================================
    # GMAIL REPORT
    # ======================================

    gmail_detail = (

        "📧 GMAIL SCREENING\n"

        f"Status: {gmail_status}\n"

        f"Candidates examined: {gmail_count('Screening examined')}\n"

        f"Screening accepted: {gmail_count('Screening accepted')}\n"

        f"Relevant jobs: {gmail_count('Screening relevant')}\n"

        f"Uncertain jobs: {gmail_count('Screening uncertain')}\n"

        f"Not relevant: {gmail_count('Screening not_relevant')}\n"

        f"Already screened: {gmail_count('Screening already_screened')}\n"

        f"Transferred to queue: {gmail_count('Transfer transferred')}\n"

        f"Location holds: {gmail_count('Transfer held')}\n"

        f"Outside preferred locations: {gmail_count('Transfer outside_location')}\n"

        f"Unverified locations: {gmail_count('Transfer unverified_location')}\n"

        f"Existing duplicates: {gmail_count('Transfer duplicates')}\n"

        f"Already queued: {gmail_count('Transfer already_queued')}\n"

        f"Already processed: {gmail_count('Transfer already_processed')}\n"

    )

    if gmail_log and not gmail_complete:

        gmail_detail += (
            "Gmail counts may be partial; check workflow logs.\n"
        )


    # ======================================
    # EMPLOYER RESEARCH REPORT
    # ======================================

    research_detail = (

        "🌐 EMPLOYER RESEARCH\n"

        f"Priority jobs: {research_count('Priority jobs found')}\n"

        f"Further review: {research_count('Jobs awaiting further review')}\n"

        f"India candidates: {research_count('India candidates')}\n"

        f"International candidates: {research_count('International candidates')}\n"

        f"Unverified locations: {research_count('Unclassified locations')}\n"

        f"Outside preferred India locations: {research_count('Outside preferred India locations')}\n"

        f"Queued/refreshed: {research_count('Queued or refreshed')}\n"

        f"Research-only employers: {research_only if research_log else 'Unavailable'}\n"

        f"Sources returning zero candidates/listings: {zero_listings if research_log else 'Unavailable'}\n"

        f"Source failures: {errors if research_log else 'Unavailable'}\n"

    )

    if failed_sources:

        research_detail += (

            "Failed sources:\n"

            + "\n".join(failed_sources)

            + "\n"

        )


    # ======================================
    # DATABASE REPORT
    # ======================================

    database_detail = (

        "🗄️ DATABASE AND INGESTION\n"

        f"New jobs inserted: {research_count('New jobs inserted')}\n"

        f"Duplicates skipped: {research_count('Duplicates skipped')}\n"

        f"Waiting queue: {waiting}\n"

        f"Queue processing failures: {research_count('Queue processing failures')}\n"

        f"Candidates not confirmed saved: {deferred}\n"

        f"Stored jobs: {research_count('Storage total jobs')}\n"

        f"24-hour insertions: {research_count('Storage daily insertions')} / 1000\n"

    )


    # ======================================
    # STORAGE PROTECTION REPORT
    # ======================================

    storage_detail = (

        "💾 STORAGE PROTECTION\n"

        f"Database: {research_field('Storage used MB')} MB / 500 MB\n"

        f"Storage usage: {research_field('Storage usage percent')}%\n"

        f"Storage status: {storage_state}\n"

        f"Ingestion paused: {storage_paused}\n"

        f"Research skipped: {research_field('Research skipped for storage protection')}\n"

        f"Measurement: {research_field('Storage measurement')}\n"

    )


    # ======================================
    # EXECUTION STATUS
    # ======================================

    if status != "success":

        processing_outcome = "Requires review"

    elif errors:

        processing_outcome = "Partial - source failure"

    else:

        processing_outcome = "Successful processing steps"

    repo = os.environ.get(
        "GITHUB_REPOSITORY",
        ""
    )

    run_id = os.environ.get(
        "GITHUB_RUN_ID",
        ""
    )

    link = (
        f"https://github.com/{repo}/actions/runs/{run_id}"
    )


    # ======================================
    # FINAL TELEGRAM MESSAGE
    # ======================================

    message = (

        "Asiq Career Assistant\n\n"

        f"{heading}\n\n"

        f"{gmail_detail}\n"

        f"{research_detail}\n"

        f"{database_detail}\n"

        f"{storage_detail}\n"

        f"Processing outcome: {processing_outcome}\n"

        "No applications submitted by this workflow.\n\n"

        f"Workflow details:\n{link}"

    )

    send_message(message)


if __name__ == "__main__":

    notify_research()
