
import argparse
import json
import os
import re
import urllib.request
import urllib.error

from career_match import classify_career, PROFILE


# ==========================================
# SUPABASE CONFIGURATION
# ==========================================

API_ROOT = (

    "https://akyvmnkosigyadculsus.supabase.co"

    "/rest/v1/rpc/"

)

PUBLIC_KEY = (

    "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o"

)

BATCH_SIZE = 25

SCREENING_VERSION = "asiq-aero-v1"


class BridgeError(Exception):

    pass


class NoRedirect(

    urllib.request.HTTPRedirectHandler

):

    def redirect_request(

        self, *args, **kwargs

    ):

        return None


# ==========================================
# SECURE RPC CONNECTION
# ==========================================

def rpc(endpoint, payload, key, timeout=30):

    allowed = {

    "career_read_gmail_screening",

    "career_record_gmail_screening",

    "career_read_gmail_pending",

    "career_promote_gmail_jobs",

    "career_hold_gmail_location_jobs"

}


    if endpoint not in allowed:

        raise BridgeError("Invalid RPC endpoint.")


    if not re.fullmatch(

        r"[0-9a-f]{64}", key or ""

    ):

        raise BridgeError(

            "Missing or invalid ingestion secret."

        )


    request = urllib.request.Request(

        API_ROOT + endpoint,

        data=json.dumps(

            payload,

            ensure_ascii=False

        ).encode("utf-8"),

        headers={

            "apikey": PUBLIC_KEY,

            "Content-Type": "application/json",

            "x-career-ingest-key": key

        },

        method="POST"

    )


    opener = urllib.request.build_opener(

        NoRedirect()

    )


    try:

        with opener.open(

            request,

            timeout=timeout

        ) as response:

            raw = response.read(65537)


    except urllib.error.HTTPError as error:

        raise BridgeError(

            "RPC rejected. HTTP " + str(error.code)

        ) from None


    except Exception:

        raise BridgeError(

            "RPC connection could not be confirmed."

        ) from None


    if len(raw) > 65536:

        raise BridgeError(

            "Unexpected response size."

        )


    try:

        result = json.loads(raw)

    except Exception:

        raise BridgeError(

            "Invalid RPC response."

        ) from None


    if not isinstance(result, dict):

        raise BridgeError(

            "Unexpected RPC response."

        )


    return result



# ==========================================
# RESPONSE VALIDATION
# ==========================================

def nonnegative_int(data, field):

    value = data.get(field)


    if type(value) is not int or value < 0:

        raise BridgeError(

            "Invalid response field: " + field

        )


    return value



# ==========================================
# READ UNSCREENED CANDIDATES
# ==========================================

def read_screening_batch(limit, key, timeout=30):

    if type(limit) is not int or not 1 <= limit <= 25:

        raise BridgeError("Invalid batch limit.")


    result = rpc(

        "career_read_gmail_screening",

        {"p_limit": limit},

        key,

        timeout

    )


    records = result.get("jobs")


    remaining = nonnegative_int(

        result,

        "unscreened_complete"

    )


    if (

        not isinstance(records, list)

        or len(records) > limit

        or len(records) > remaining

        or (not records and remaining > 0)

    ):

        raise BridgeError(

            "Invalid Gmail candidate response."

        )


    seen = set()


    for job in records:


        if not isinstance(job, dict):

            raise BridgeError("Invalid candidate.")


        for field in (

            "job_url",

            "company",

            "job_title",

            "location"

        ):


            if (

                not isinstance(job.get(field), str)

                or not job[field].strip()

            ):

                raise BridgeError(

                    "Incomplete candidate metadata."

                )


        if not re.fullmatch(

            r"https://www\.linkedin\.com/jobs/view/[0-9]{1,20}",

            job["job_url"]

        ):

            raise BridgeError("Invalid job URL.")


        if job["job_url"] in seen:

            raise BridgeError(

                "Duplicate candidate received."

            )


        seen.add(job["job_url"])


        if job.get("processing_status") not in {

            "pending",

            "processed"

        }:

            raise BridgeError(

                "Unexpected candidate status."

            )


    return records, remaining



# ==========================================
# PREPARE CAREER CLASSIFICATION
# ==========================================

def prepare_screening(records):

    if PROFILE.get("version") != SCREENING_VERSION:

        raise BridgeError(

            "Career profile version mismatch."

        )


    payload = []


    counts = {

        "relevant": 0,

        "uncertain": 0,

        "not_relevant": 0

    }


    for job in records:


        result = classify_career(job)


        label = result.get(

            "career_relevance"

        )


        reason = result.get(

            "relevance_reason"

        )


        if (

            label not in counts

            or not isinstance(reason, str)

            or not reason.strip()

            or len(reason) > 1000

        ):

            raise BridgeError(

                "Invalid screening classification."

            )


        counts[label] += 1


        payload.append({

            "job_url": job["job_url"],

            "company": job["company"],

            "job_title": job["job_title"],

            "location": job["location"],

            "career_relevance": label,

            "relevance_reason": reason

        })


    return payload, counts



# ==========================================
# SAVE CLASSIFICATION RESULTS
# ==========================================

def save_screening_batch(

    payload, expected, key, timeout=30

):

    result = rpc(

        "career_record_gmail_screening",

        {"p_jobs": payload},

        key,

        timeout

    )


    fields = (

        "accepted",

        "relevant",

        "uncertain",

        "not_relevant",

        "already_screened"

    )


    counts = {

        field: nonnegative_int(result, field)

        for field in fields

    }


    saved = (

        counts["relevant"]

        + counts["uncertain"]

        + counts["not_relevant"]

    )


    if (

        counts["accepted"] != len(payload)

        or saved + counts["already_screened"]

        != counts["accepted"]

    ):

        raise BridgeError(

            "Screening acknowledgement mismatch."

        )


    for field in (

        "relevant",

        "uncertain",

        "not_relevant"

    ):


        if counts[field] > expected[field]:

            raise BridgeError(

                "Screening classification mismatch."

            )


    return counts



# ==========================================
# PROCESS SCREENING BATCHES
# ==========================================

def screen_pending(limit, key, timeout=30):

    if type(limit) is not int or not 1 <= limit <= 1000:

        raise BridgeError(

            "Invalid screening run limit."

        )


    summary = {

        "examined": 0,

        "accepted": 0,

        "relevant": 0,

        "uncertain": 0,

        "not_relevant": 0,

        "already_screened": 0,

        "remaining": None

    }


    seen = set()


    while summary["examined"] < limit:


        batch_limit = min(

            BATCH_SIZE,

            limit - summary["examined"]

        )


        records, remaining = read_screening_batch(

            batch_limit,

            key,

            timeout

        )


        summary["remaining"] = remaining


        if not records:

            break


        for job in records:


            if job["job_url"] in seen:

                raise BridgeError(

                    "Candidate repeated across batches."

                )


            seen.add(job["job_url"])


        payload, predicted = prepare_screening(

            records

        )


        result = save_screening_batch(

            payload,

            predicted,

            key,

            timeout

        )


        summary["examined"] += len(records)


        for field in (

            "accepted",

            "relevant",

            "uncertain",

            "not_relevant",

            "already_screened"

        ):

            summary[field] += result[field]


        print(

            "Screening batch confirmed:",

            result["accepted"],

            flush=True

        )


    # Obtain final remaining count using a read-only call.

    _, remaining = read_screening_batch(

        1,

        key,

        timeout

    )


    summary["remaining"] = remaining


    return summary



# ==========================================
# MANUAL SCREENING ENTRY POINT
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description="Screen staged Gmail jobs."

    )


    parser.add_argument(

        "--limit",

        type=int,

        default=25

    )


    args = parser.parse_args()


    key = os.environ.get(

        "CAREER_INGEST_KEY", ""

    )


    print("=== LIVE CAREER SCREENING ===")

    print("Screening limit:", args.limit)


    try:

        summary = screen_pending(

            args.limit,

            key

        )


    except BridgeError as error:

        print("Screening stopped:", error)

        raise SystemExit(

            "Check confirmed database results before retrying."

        ) from None


    except Exception:

        raise SystemExit(

            "Unexpected screening failure. Verify database state."

        ) from None


    print("=== SCREENING SUMMARY ===")

    print("Candidates inspected:", summary["examined"])

    print("Confirmed accepted:", summary["accepted"])

    print("Relevant:", summary["relevant"])

    print("Uncertain:", summary["uncertain"])

    print("Not relevant:", summary["not_relevant"])

    print("Already screened:", summary["already_screened"])

    print("Remaining unscreened:", summary["remaining"])

    print("No private job details logged.")

    print("No main job transfer requested.")

    print("No emails modified.")

    print("No applications submitted.")

    print("GMAIL CAREER SCREENING COMPLETED.")



if __name__ == "__main__":

    main()
