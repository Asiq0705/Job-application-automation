"""Conservative location and sponsorship hints; unknowns stay reviewable."""
import re

PREFERRED = {
    "chennai": r"chennai|madras|sriperumbudur|oragadam|tambaram|chengalpattu|mahabalipuram",
    "bengaluru": r"bengaluru|bangalore|bengalooru|whitefield|electronic city|electronics city|devarajeevanahalli|devanahalli|yelahanka|hoskote|hosakote|marathahalli|bellandur|sarjapur|koramangala|indiranagar|hebbal|manyata|peenya|yeshwanthpur|yesvantpur|rajajinagar|jayanagar|jp nagar|banashankari|kengeri|kr puram|krishnarajapuram|mahadevapura|bommasandra|jigani|anekal|attibele|nelamangala|doddaballapur|dodballapur|bagalur|bidadi",
    "kerala": r"kerala|kochi|cochin|ernakulam|thiruvananthapuram|trivandrum|kollam|pathanamthitta|alappuzha|alleppey|kottayam|idukki|thrissur|trichur|palakkad|palghat|malappuram|kozhikode|calicut|wayanad|kannur|kasaragod|kasargod",
}
OTHER_INDIA = r"hyderabad|secunderabad|pune|mumbai|bombay|delhi|noida|gurgaon|gurugram|kolkata|calcutta|ahmedabad|vadodara|surat|coimbatore|trichy|tiruchirappalli|madurai|mysore|mysuru|hosur|nagpur|indore|lucknow|jaipur|bhubaneswar|visakhapatnam|kanpur|goa|rajkot|nashik|mangaluru|mangalore"
COUNTRIES = {
    "United States": r"united states|u\.?s\.?a\.?|california|mississippi|texas|florida|alabama|virginia|colorado|washington state|massachusetts|maryland|new mexico|arizona|utah|ohio|michigan|new york|long beach|silver spring|stennis space center|cape canaveral|hawthorne|seattle|huntsville",
    "United Arab Emirates": r"united arab emirates|u\.?a\.?e\.?|abu dhabi|dubai|sharjah|ras al khaimah|al ain",
    "Saudi Arabia": r"saudi arabia|ksa|riyadh|jeddah|dammam|dhahran",
    "Qatar": r"qatar|doha", "Oman": r"oman|muscat", "Bahrain": r"bahrain|manama", "Kuwait": r"kuwait",
    "United Kingdom": r"united kingdom|u\.?k\.?|england|scotland|wales|london|bristol|glasgow",
    "Germany": r"germany|deutschland|munich|münchen|bavaria|bayern|parsdorf|ottobrunn|berlin|hamburg|bremen",
    "France": r"france|paris|toulouse", "Italy": r"italy|italia|rome|turin|milano", "Spain": r"spain|españa|madrid|barcelona|elche",
    "Sweden": r"sweden|sverige|kiruna|stockholm|norrbotten", "Norway": r"norway|oslo", "Finland": r"finland|helsinki",
    "Netherlands": r"netherlands|delft|amsterdam", "Belgium": r"belgium|brussels", "Luxembourg": r"luxembourg",
    "Switzerland": r"switzerland|zurich|zürich|geneva", "Japan": r"japan|tokyo|osaka|nagoya",
    "Singapore": r"singapore", "Australia": r"australia|sydney|melbourne|brisbane|queensland",
    "New Zealand": r"new zealand|auckland|christchurch|nz", "Canada": r"canada|ontario|quebec|montréal|montreal|toronto|vancouver",
    "South Korea": r"south korea|republic of korea|seoul", "Taiwan": r"taiwan|taipei", "Malaysia": r"malaysia|kuala lumpur",
    "Indonesia": r"indonesia|jakarta", "Thailand": r"thailand|bangkok", "Vietnam": r"vietnam|ho chi minh",
    "Brazil": r"brazil|brasil|são paulo", "Poland": r"poland|warsaw", "Czechia": r"czechia|czech republic|prague",
    "Austria": r"austria|vienna", "Ireland": r"ireland|dublin", "Portugal": r"portugal|lisbon", "Denmark": r"denmark|copenhagen",
    "South Africa": r"south africa|cape town|johannesburg",
}

def has(pattern, text):
    return bool(re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I))

def classify_location(location):
    location = location or ""
    preferred = [group for group, pattern in PREFERRED.items() if has(pattern, location)]
    # "Indiana" does not match India. Avoid guessing from bare "IN" / "CA".
    indian = bool(preferred or has(OTHER_INDIA, location) or has(r"india|tamil nadu|karnataka", location))
    external = [country for country, pattern in COUNTRIES.items() if has(pattern, location)]
    other_india = has(OTHER_INDIA, location)
    if (external and indian) or len(external) > 1 or len(preferred) > 1 or (preferred and other_india):
        return "unknown", None
    if external:
        return "abroad", external[0]
    if preferred:
        return preferred[0], "India"
    if indian:
        return ("other_india" if other_india else "unknown"), "India"
    return "unknown", None

# Only explicit, narrowly worded sponsorship statements are candidates for
# classification. All other wording, mixed/conflicting claims and country
# restrictions remain for human review.
VISA_NO = re.compile(r"\b(?:visa sponsorship (?:is|will be) not (?:available|provided|offered)|(?:we|the company) (?:do not|does not|will not|cannot|are unable to|is unable to) (?:provide|offer) (?:work )?visa sponsorship)\b", re.I)
VISA_YES = re.compile(r"\b(?:visa sponsorship is available|(?:we|the company) (?:offer|provide|offers|provides) (?:work )?visa sponsorship)\b", re.I)
MOVE_NO = re.compile(r"\brelocation (?:assistance|support) (?:is|will be) not (?:available|provided|offered)\b", re.I)
MOVE_YES = re.compile(r"\b(?:relocation (?:assistance|support) is (?:available|provided)|(?:we|the company) (?:offer|provide|offers|provides) relocation (?:assistance|support))\b", re.I)

def evidence(description, positive, negative):
    # Do not infer a promise or denial from ambiguous wording. Retain the
    # exact contextual excerpt for a future human verification step.
    yes, no = positive.search(description), negative.search(description)
    if yes and no:
        return "unknown", None
    m = no or yes
    if not m:
        return "unknown", None
    start = max(0, m.start() - 90)
    end = min(len(description), m.end() + 90)
    excerpt = description[start:end]
    # Denials also need human review (could be conditional, e.g. for some roles).
    # This version takes a conservative policy: never confirm or deny from text.
    return "unknown", excerpt

def classify_job(job):
    group, country = classify_location(job.get("location"))
    description = job.get("job_description") or ""
    visa, visa_evidence = evidence(description, VISA_YES, VISA_NO)
    move, move_evidence = evidence(description, MOVE_YES, MOVE_NO)
    if group in {"chennai","bengaluru","kerala","other_india"}:
        visa, visa_evidence = "not_applicable", None
    category = "needs_review"
    if group == "abroad":
        category = "visa_relocation_unknown"
    notes = ["Location needs verification" if group == "unknown" else "Location classified from listing"]
    if group == "abroad":
        notes.append("Visa and relocation support require human verification")
    if visa_evidence or move_evidence:
        notes.append("Possible relevant wording captured; not independently confirmed")
    return {"location_group":group,"country":country,
            "visa_status":visa,"relocation_status":move,
            "eligibility_category":category,"eligibility_notes":"; ".join(notes),
            "visa_evidence":visa_evidence,"relocation_evidence":move_evidence}
