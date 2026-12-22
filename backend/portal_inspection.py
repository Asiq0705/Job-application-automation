"""Read public application form metadata for selected jobs; never fill or submit."""
import json
import os
import re
import urllib.request
import urllib.error
from urllib.parse import urlsplit

ROOT = "https://akyvmnkosigyadculsus.supabase.co/rest/v1/rpc/"
PUBLIC_KEY = "sb_publishable_TVV6Hm1yp9g5Dh4qel7UbQ_Uw8INJ2o"
LIMIT = 5
UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
SLUG = r"[A-Za-z0-9_-]+"
HOSTS = {
    "jobs.ashbyhq.com": "ashby",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
    "job-boards.greenhouse.io": "greenhouse",
    "boards.greenhouse.io": "greenhouse",
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def rpc(endpoint, payload, key):
    if endpoint not in {"career_read_portal_candidates", "career_record_portal_inspection"}:
        raise RuntimeError("Invalid endpoint")
    req = urllib.request.Request(
        ROOT + endpoint, data=json.dumps(payload).encode(), method="POST",
        headers={"apikey": PUBLIC_KEY, "Content-Type": "application/json",
                 "x-career-ingest-key": key})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
            raw = response.read(1000001)
        if len(raw) > 1000000:
            raise ValueError("Large response")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("Invalid response")
        return result
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Inspection RPC HTTP " + str(exc.code)) from None
    except Exception:
        raise RuntimeError("Inspection RPC response unavailable") from None


def parse_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        return None
    try:
        u = urlsplit(url)
        adapter = HOSTS.get(u.netloc.lower())
        if u.scheme != "https" or not adapter or u.username or u.password:
            return None
        path = u.path.rstrip("/")
        if adapter in {"ashby", "lever"}:
            suffix = "application" if adapter == "ashby" else "apply"
            m = re.fullmatch(rf"/({SLUG})/({UUID})(?:/{suffix})?", path)
            if not m:
                return None
            base = "https://" + u.netloc.lower() + "/" + m[1] + "/" + m[2]
            return adapter, base, base + "/" + suffix
        m = re.fullmatch(rf"/({SLUG})/jobs/([0-9]{{1,20}})", path)
        if not m:
            return None
        base = "https://" + u.netloc.lower() + "/" + m[1] + "/jobs/" + m[2]
        return adapter, base, base
    except ValueError:
        return None


def result(adapter, status, reason, fields=None):
    return dict(adapter=adapter, status=status, reason=reason, fields=fields or [])


def plan(job):
    parsed = parse_url(job.get("job_url"))
    if not parsed:
        return None, result("unsupported", "unsupported", "Portal not supported; open the official listing manually.")
    app = job.get("application_url")
    if app and parse_url(app) != parsed:
        return None, result(parsed[0], "restricted", "Stored application link does not match the supported listing.")
    return parsed, None


# This script reads labels and input types only: never input values, HTML or screenshots.
READ_FIELDS = r"""els => els.map(e=>{
  const clean=x=>String(x||'').replace(/\s+/g,' ').trim().slice(0,250);
  const labelled=x=>String(x.getAttribute('aria-labelledby')||'').split(/\s+/)
    .map(id=>document.getElementById(id)?.textContent||'').join(' ');
  const type=(e.getAttribute('type')||e.tagName.toLowerCase()).toLowerCase();
  const label=clean(labelled(e)||e.getAttribute('aria-label')||
    Array.from(e.labels||[]).map(l=>l.textContent).join(' ')||
    e.getAttribute('placeholder')||e.getAttribute('name')||'Unlabelled field');
  const container=e.closest('fieldset,[role="radiogroup"]');
  const group=container?clean(labelled(container)||container.getAttribute('aria-label')||
    container.querySelector('legend')?.textContent):'';
  return {label,type:type.slice(0,40),group,
    required_marker:!!(e.required||e.getAttribute('aria-required')==='true'||/\*\s*$/.test(label))};
})"""


def inspect(browser, parsed):
    adapter, base, target = parsed
    context = browser.new_context(accept_downloads=False, service_workers="block")
    try:
        page = context.new_page()

        def guard(route):
            request = route.request
            # Restrict main document navigation to the same job, never follow external redirects.
            if request.is_navigation_request() and request.frame == page.main_frame:
                if parse_url(request.url) != parsed:
                    route.abort()
                    return
            # No non-read navigation, no external form POST from this worker.
            # Some ATSs need read-only GraphQL POSTs for rendering, so their
            # resource requests are allowed; the worker never enters data.
            if request.is_navigation_request() and request.method not in {"GET", "HEAD"}:
                route.abort()
                return
            route.continue_()

        context.route("**/*", guard)
        response = page.goto(target, wait_until="domcontentloaded", timeout=25000)
        if not response or parse_url(page.url) != parsed:
            return result(adapter, "restricted", "Application navigation could not be verified.")
        if response.status in (401, 403, 429):
            return result(adapter, "restricted", "Portal requires access or has limited automated requests.")
        if response.status >= 400:
            return result(adapter, "unavailable", "Public application page unavailable.")
        from playwright.sync_api import TimeoutError
        try:
            page.locator('input[type="email"]:visible, input[autocomplete="email"]:visible').first.wait_for(timeout=10000)
        except TimeoutError:
            pass
        if parse_url(page.url) != parsed:
            return result(adapter, "restricted", "Application redirected outside the selected job.")
        barriers = page.locator('input[type="password"]:visible, iframe[src*="captcha"]:visible, iframe[src*="turnstile"]:visible')
        if barriers.count():
            return result(adapter, "restricted", "Login or challenge detected; manual review required.")
        controls = page.locator('input:visible:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]), textarea:visible, select:visible')
        # File upload inputs can be visually hidden behind accessible file buttons.
        fields = controls.evaluate_all(READ_FIELDS)
        file_fields = page.locator('input[type="file"]:not(:visible)').evaluate_all(READ_FIELDS)
        fields += file_fields
        email = any(f["type"] == "email" or f["label"].lower() in {"email", "email address"} for f in fields)
        upload = any(f["type"] == "file" for f in fields)
        if not email or not upload or len(fields) > 100:
            return result(adapter, "unavailable", "Recognizable public application form not confirmed; review manually.")
        out = result(adapter, "inspected", "Public form metadata only; eligibility and submission permission are unverified.", fields)
        if len(json.dumps(out, ensure_ascii=False).encode()) > 60000:
            return result(adapter, "unavailable", "Form metadata exceeded the inspection limit.")
        return out
    except Exception:
        return result(adapter, "unavailable", "Public form inspection did not complete; review manually.")
    finally:
        context.close()


def main():
    key = os.environ.get("CAREER_INGEST_KEY", "")
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise SystemExit("Invalid ingestion credential.")
    jobs = rpc("career_read_portal_candidates", {"p_limit": LIMIT}, key).get("jobs")
    if not isinstance(jobs, list) or len(jobs) > LIMIT:
        raise RuntimeError("Invalid candidate response")
    counts = dict(inspected=0, unsupported=0, restricted=0, unavailable=0, stale=0, saved=0)
    if jobs:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for job in jobs:
                    if not isinstance(job, dict) or not re.fullmatch(UUID, str(job.get("id", ""))):
                        raise RuntimeError("Invalid candidate record")
                    parsed, outcome = plan(job)
                    if parsed:
                        outcome = inspect(browser, parsed)
                    saved = rpc("career_record_portal_inspection", {
                        "p_job_id": job["id"], "p_job_url": job.get("job_url"),
                        "p_application_url": job.get("application_url"),
                        "p_expected_at": job.get("decision_at"), "p_result": outcome
                    }, key)
                    if saved.get("ok") is True:
                        counts[outcome["status"]] += 1
                        counts["saved"] += 1
                    elif saved.get("ok") is False and saved.get("reason") == "stale":
                        counts["stale"] += 1
                    else:
                        raise RuntimeError("Inspection acknowledgement invalid")
            finally:
                browser.close()
    print("=== PORTAL INSPECTION SUMMARY ===")
    print("Candidates retrieved:", len(jobs))
    for field, value in counts.items():
        print(field.capitalize() + ":", value)
    print("No profile or resume retrieved.")
    print("No fields filled, files uploaded or applications submitted.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
