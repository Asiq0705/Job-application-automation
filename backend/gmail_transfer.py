
import argparse
import os
import re

from gmail_bridge import (

    rpc,

    BridgeError,

    nonnegative_int

)

from career_match import classify_career

from job_eligibility import screen_jobs


BATCH_SIZE = 25

PREFERRED_INDIA = {

    "chennai",

    "bengaluru",

    "kerala"

}


# ==========================================
# READ RELEVANT GMAIL CANDIDATES
# ==========================================

def read_pending(limit, key, timeout=30):

    result = rpc(

        "career_read_gmail_pending",

        {"p_limit": limit},

        key,

        timeout

    )


    records = result.get("jobs")

    remaining = nonnegative_int(

        result,

        "pending_jobs"

    )


    if (

        not isinstance(records, list)

        or len(records) > limit

        or len(records) > remaining

        or (not records and remaining > 0)

    ):

        raise BridgeError(

            "Invalid pending Gmail response."

        )


    seen = set()


    for job in records:


        if not isinstance(job, dict):

            raise BridgeError(

                "Invalid job record."

            )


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

                    "Missing job metadata."

                )


        if not re.fullmatch(

            r"https://www\.linkedin\.com/jobs/view/[0-9]{1,20}",

            job["job_url"]

        ):

            raise BridgeError(

                "Invalid job URL."

            )


        if job["job_url"] in seen:

            raise BridgeError(

                "Duplicate job returned."

            )


        seen.add(job["job_url"])


    return records, remaining



# ==========================================
# PREPARE REGION-SCREENED JOBS
# ==========================================

def prepare_transfer(records):

    transferable = []

    held = []


    for record in records:


        relevance = classify_career(record)


        if relevance["career_relevance"] != "relevant":

            raise BridgeError(

                "Stored career classification needs review."

            )


        candidate = {

            **record,

            "source": "Gmail - LinkedIn Job Alerts",

            "job_description": "",

            "application_url": record["job_url"]

        }


        job = screen_jobs([candidate])[0]


        group = job.get("location_group")

        country = job.get("country")



        # Detect possible conflicting state references.

        location = record["location"]


        conflicting_state = (

            group == "bengaluru"

            and bool(re.search(

                r"\btamil nadu\b|\bkerala\b",

                location,

                re.I

            ))

        ) or (

            group == "chennai"

            and bool(re.search(

                r"\bkarnataka\b|\bkerala\b",

                location,

                re.I

            ))

        ) or (

            group == "kerala"

            and bool(re.search(

                r"\bkarnataka\b|\btamil nadu\b",

                location,

                re.I

            ))

        )



        # ==================================
        # HOLD NON-PREFERRED LOCATIONS
        # ==================================

        hold_reason = None


        if conflicting_state:

            hold_reason = "location_unverified"


        elif group == "other_india":

            hold_reason = "outside_preferred_india"


        elif group not in PREFERRED_INDIA | {"abroad"}:

            hold_reason = "location_unverified"


        elif group in PREFERRED_INDIA and country != "India":

            hold_reason = "location_unverified"


        elif group == "abroad" and (

            not country or country == "India"

        ):

            hold_reason = "location_unverified"



        if hold_reason:


            held.append({

                "job_url": record["job_url"],

                "company": record["company"],

                "job_title": record["job_title"],

                "location": record["location"],

                "location_hold_reason": hold_reason

            })


            continue



        # ==================================
        # PREPARE VALID JOB FOR TRANSFER
        # ==================================

        transferable.append({

            "job_url": record["job_url"],

            "company": record["company"],

            "job_title": record["job_title"],

            "location": record["location"],

            "match_reason":

                relevance["relevance_reason"],

            "country": country,

            "location_group": group,

            "eligibility_category":

                job.get("eligibility_category"),

            "eligibility_notes":

                job.get("eligibility_notes", "")

                + "; Gmail alert only. Full requirements "

                "and vacancy availability require verification."

        })


    return transferable, held



# ==========================================
# SAVE LOCATION HOLDS
# ==========================================

def save_location_holds(

    records, key, timeout=30

):

    result = rpc(

        "career_hold_gmail_location_jobs",

        {"p_jobs": records},

        key,

        timeout

    )


    accepted = nonnegative_int(

        result, "accepted"

    )

    held = nonnegative_int(

        result, "held"

    )

    existing = nonnegative_int(

        result, "already_held"

    )


    if (

        accepted != len(records)

        or held + existing != accepted

    ):

        raise BridgeError(

            "Location review acknowledgement mismatch."

        )


    return held, existing



# ==========================================
# TRANSFER SUITABLE JOBS TO MAIN QUEUE
# ==========================================

def promote_batch(records, key, timeout=30):

    result = rpc(

        "career_promote_gmail_jobs",

        {"p_jobs": records},

        key,

        timeout

    )


    fields = (

        "accepted",

        "handed_off",

        "queued_or_refreshed",

        "duplicates",

        "already_queued",

        "already_processed"

    )


    counts = {

        field: nonnegative_int(result, field)

        for field in fields

    }


    if (

        counts["accepted"] != len(records)

        or counts["handed_off"]

        + counts["already_processed"]

        != counts["accepted"]

        or counts["queued_or_refreshed"]

        + counts["duplicates"]

        + counts["already_queued"]

        != counts["handed_off"]

    ):

        raise BridgeError(

            "Job transfer acknowledgement mismatch."

        )


    return counts



# ==========================================
# PRODUCTION TRANSFER ENGINE
# ==========================================

def transfer_pending(limit, key, timeout=30):

    if type(limit) is not int or not 1 <= limit <= 1000:

        raise BridgeError(

            "Invalid transfer limit."

        )


    summary = {

        "examined": 0,

        "held": 0,

        "already_held": 0,

        "outside_location": 0,

        "unverified_location": 0,

        "transferred": 0,

        "duplicates": 0,

        "already_queued": 0,

        "already_processed": 0,

        "remaining": None

    }


    seen = set()


    while summary["examined"] < limit:


        batch_limit = min(

            BATCH_SIZE,

            limit - summary["examined"]

        )


        records, remaining = read_pending(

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


        transferable, held = prepare_transfer(

            records

        )


        if len(transferable) + len(held) != len(records):

            raise BridgeError(

                "Candidate routing mismatch."

            )


        # Save held records before proceeding.

        if held:


            new_holds, existing_holds = save_location_holds(

                held,

                key,

                timeout

            )


            summary["held"] += new_holds

            summary["already_held"] += existing_holds


            summary["outside_location"] += sum(

                job["location_hold_reason"]

                == "outside_preferred_india"

                for job in held

            )


            summary["unverified_location"] += sum(

                job["location_hold_reason"]

                == "location_unverified"

                for job in held

            )


            print(

                "Location review batch confirmed:",

                len(held),

                flush=True

            )


        if transferable:


            result = promote_batch(

                transferable,

                key,

                timeout

            )


            summary["transferred"] += result[

                "queued_or_refreshed"

            ]


            summary["duplicates"] += result[

                "duplicates"

            ]


            summary["already_queued"] += result[

                "already_queued"

            ]


            summary["already_processed"] += result[

                "already_processed"

            ]


            print(

                "Transfer batch confirmed:",

                result["accepted"],

                flush=True

            )


        summary["examined"] += len(records)



    # Verify remaining pending candidates.

    _, remaining = read_pending(

        1,

        key,

        timeout

    )


    summary["remaining"] = remaining


    return summary



# ==========================================
# OFFLINE LOCATION ROUTING TESTS
# ==========================================

def self_test():

    cases = [

        ("Chennai, India", "transfer"),

        ("Hoskote (On-site)", "transfer"),

        ("Whitefield, Bengaluru", "transfer"),

        ("Kochi, Kerala", "transfer"),

        ("Dubai, UAE", "transfer"),

        ("London, United Kingdom", "transfer"),

        ("Hyderabad, India", "outside_preferred_india"),

        ("Mumbai, India", "outside_preferred_india"),

        ("India (Remote)", "location_unverified"),

        ("Unknown", "location_unverified"),

        ("Bagalur, Tamil Nadu", "location_unverified")

    ]


    for index, (location, expected) in enumerate(

        cases, start=1

    ):


        record = {

            "company": "Example Company",

            "job_title": "Mechanical Engineer",

            "location": location,

            "job_url":

                "https://www.linkedin.com/jobs/view/"

                + str(index)

        }


        transferable, held = prepare_transfer(

            [record]

        )


        if transferable:

            actual = "transfer"

        elif held:

            actual = held[0]["location_hold_reason"]

        else:

            raise AssertionError(

                "Job was not routed."

            )


        if actual != expected:

            raise AssertionError(

                "Location routing test failed: "

                + location

            )


        print("PASS:", location, "->", actual)


    print("Location routing tests passed: 11/11")



# ==========================================
# MANUAL ENTRY POINT
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description="Transfer screened Gmail opportunities."

    )


    parser.add_argument(

        "--limit",

        type=int,

        default=25

    )


    parser.add_argument(

        "--self-test",

        action="store_true"

    )


    args = parser.parse_args()


    if args.self_test:

        self_test()

        return


    key = os.environ.get(

        "CAREER_INGEST_KEY", ""

    )


    try:

        summary = transfer_pending(

            args.limit,

            key

        )


    except BridgeError as error:

        print("Transfer stopped:", error)

        raise SystemExit(

            "Verify database state before retrying."

        ) from None


    except Exception:

        raise SystemExit(

            "Unexpected transfer error."

        ) from None


    print("=== GMAIL TRANSFER SUMMARY ===")


    for field, value in summary.items():

        print(field + ":", value)


    print("No private job details logged.")

    print("No main database insertion requested.")

    print("No applications submitted.")

    print("PRODUCTION GMAIL TRANSFER COMPLETED.")



if __name__ == "__main__":

    main()
