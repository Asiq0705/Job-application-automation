
import re


# ==========================================
# CAREER PROFILE
# ==========================================

PROFILE = {

    "version": "asiq-aero-v1",

    "education": "B.Tech Aeronautical Engineering",

    "career_focus": [

        "Aeronautical Engineering",
        "Aerospace Engineering",
        "Propulsion",
        "CFD",
        "Simulation",
        "Mechanical Design",
        "Thermal Engineering",
        "Structural Analysis",
        "CAD",
        "CAE",
        "FEA",
        "Manufacturing Engineering"

    ],

    "experience_level": "Early career",

    "preferred_india_locations": [

        "chennai",
        "bengaluru",
        "kerala"

    ],

    "preferred_international_regions": [

        "GCC"

    ]

}


# ==========================================
# RELEVANT CAREER PATTERNS
# ==========================================

RELEVANT_PATTERNS = [

    (
        "Aerospace and aeronautical engineering",
        r"\b(aerospace|aeronautical|airframe|"
        r"airworthiness|avionics)\b"
    ),

    (
        "Propulsion and rocket engineering",
        r"\b(propulsion|rocket engineer|"
        r"combustion|powerplant|power plant|"
        r"turbomachinery|rotordynamics|"
        r"rocket engine)\b"
    ),

    (
        "CFD and aerodynamics",
        r"\b(cfd|computational fluid dynamics|"
        r"aerodynamics|aerodynamicist|"
        r"aerothermal|aeroacoustics|"
        r"fluid dynamics|fluid mechanics|"
        r"fluids engineer)\b"
    ),

    (
        "Thermal engineering",
        r"\b(thermal engineer|thermal analyst|"
        r"thermal analysis|heat transfer|"
        r"thermofluids|thermodynamics|hvac engineer)\b"
    ),

    (
        "Simulation and CAE",
        r"\b(simulation engineer|simulation analyst|"
        r"cae|fea|finite element|ansys|"
        r"computational mechanics)\b"
    ),

    (
        "Mechanical engineering and design",
        r"\b(mechanical engineer|mechanical design|"
        r"mechanical designer|cad engineer|"
        r"cad designer|cad technician|"
        r"catia|solidworks)\b"
    ),

    (
        "Structural engineering",
        r"\b(structural engineer|structures engineer|"
        r"structural analyst|stress engineer|"
        r"structural analysis|stress analyst)\b"
    ),

    (
        "Manufacturing engineering",
        r"\b(manufacturing engineer|"
        r"manufacturing engineering|"
        r"manufacturing trainee|"
        r"tooling engineer)\b"
    ),

    (
        "Flight physics and aircraft systems",
        r"\b(flight physics|flight mechanics|"
        r"flight dynamics|aircraft systems|"
        r"aircraft maintenance engineer|"
        r"flight test engineer)\b"
    ),

    (
        "Space engineering",
        r"\b(spacecraft engineer|satellite systems|"
        r"space systems engineer|"
        r"launch vehicle engineer|"
        r"spacecraft systems)\b"
    )

]


# ==========================================
# CLEARLY UNRELATED CAREER PATTERNS
# ==========================================

UNRELATED_PATTERNS = [

    (
        "Housekeeping and hospitality",
        r"\b(housekeeping|room attendant|"
        r"waiter|waitress|bartender|"
        r"hotel receptionist|chef)\b"
    ),

    (
        "Human resources and recruitment",
        r"\b(hr assistant|hr administrator|"
        r"human resources|recruiter|"
        r"talent acquisition)\b"
    ),

    (
        "Business and management information",
        r"\b(mis analyst|business analyst|"
        r"scrum master|financial analyst|"
        r"investment analyst|accountant|"
        r"auditor)\b"
    ),

    (
        "Marketing and general sales",
        r"\b(digital marketing|"
        r"marketing executive|"
        r"sales executive|"
        r"telecaller|"
        r"social media manager)\b"
    ),

    (
        "Unrelated administrative roles",
        r"\b(data entry operator|"
        r"office receptionist|"
        r"front desk executive|"
        r"customer service representative)\b"
    )

]


# ==========================================
# TECHNICAL CONTEXT
# ==========================================

TECHNICAL_CONTEXT = re.compile(

    r"\b(engineer|engineering|research|"
    r"scientist|technician|designer|"
    r"analyst|analysis|specialist|"
    r"developer|intern|internship|"
    r"graduate|trainee|aerodynamicist|"
    r"physics|mechanics|systems)\b",

    re.IGNORECASE

)


AMBIGUOUS_PATTERNS = re.compile(

    r"\b(engineer|engineering|analyst|"
    r"designer|research|intern|"
    r"internship|graduate|trainee|"
    r"operations|specialist|"
    r"technician|quality|production|"
    r"maintenance|systems)\b",

    re.IGNORECASE

)


COMPANY_CONTEXT = re.compile(

    r"\b(aerospace|aeronautics|aviation|"
    r"aircraft|propulsion|rockets|"
    r"spacecraft|satellite)\b",

    re.IGNORECASE

)


# ==========================================
# CLASSIFICATION ENGINE
# ==========================================

def classify_career(job):

    title = str(
        job.get("job_title") or ""
    ).strip()

    company = str(
        job.get("company") or ""
    ).strip()

    if not title:

        return {

            "career_relevance": "uncertain",

            "relevance_reason":
                "Job title is missing."

        }


    positive = [

        label

        for label, pattern in RELEVANT_PATTERNS

        if re.search(
            pattern,
            title,
            re.IGNORECASE
        )

    ]


    negative = [

        label

        for label, pattern in UNRELATED_PATTERNS

        if re.search(
            pattern,
            title,
            re.IGNORECASE
        )

    ]


    # Conflicting signals must be reviewed.

    if positive and negative:

        return {

            "career_relevance": "uncertain",

            "relevance_reason":
                "Both technical and unrelated "
                "career signals detected. "
                "Full job description required."

        }


    # Strong technical career match.

    if positive and TECHNICAL_CONTEXT.search(title):

        return {

            "career_relevance": "relevant",

            "relevance_reason":

                "Potential career match: "
                + "; ".join(positive)
                + ". Full eligibility remains unverified."

        }


    # Clearly unrelated role.

    if negative:

        return {

            "career_relevance": "not_relevant",

            "relevance_reason":

                "; ".join(negative)
                + ". Outside current career profile."

        }


    # Technical industry name alone does not
    # establish that the role is relevant.

    if COMPANY_CONTEXT.search(company):

        return {

            "career_relevance": "uncertain",

            "relevance_reason":

                "Company may operate in a relevant "
                "technical industry. Role requirements "
                "need verification."

        }


    # Preserve broad or ambiguous job titles.

    if positive or AMBIGUOUS_PATTERNS.search(title):

        return {

            "career_relevance": "uncertain",

            "relevance_reason":

                "Possible transferable or technical "
                "opportunity. Full job description "
                "required."

        }


    # Unknown roles are retained rather than
    # permanently rejected.

    return {

        "career_relevance": "uncertain",

        "relevance_reason":

            "Career relevance cannot be confirmed "
            "from the available title."

    }



# ==========================================
# CLASSIFICATION SELF-TESTS
# ==========================================

def self_test():

    cases = [

        ("Propulsion Engineer", "relevant"),

        ("CFD Engineer", "relevant"),

        ("Aerodynamics Engineer I", "relevant"),

        ("Mechanical Design Engineer", "relevant"),

        ("Thermal Engineer", "relevant"),

        ("Manufacturing Engineer", "relevant"),

        ("Structural Analyst", "relevant"),

        ("Flight Physics Engineer", "relevant"),

        ("Graduate Engineer Trainee", "uncertain"),

        ("Design Engineer", "uncertain"),

        ("Analyst", "uncertain"),

        ("Operations Coordinator", "uncertain"),

        ("MIS Analyst", "not_relevant"),

        (
            "Business Analyst and Scrum Master",
            "not_relevant"
        ),

        ("Housekeeping Attendant", "not_relevant"),

        ("HR Assistant", "not_relevant"),

        ("Accountant", "not_relevant"),

        ("Aerospace Business Analyst", "uncertain"),

        ("", "uncertain")

    ]


    passed = 0


    for title, expected in cases:

        result = classify_career({

            "job_title": title,

            "company": "Example Company"

        })


        actual = result["career_relevance"]


        if actual != expected:

            raise AssertionError(

                f"Classification test failed: "
                f"{title!r}. "

                f"Expected {expected}, got {actual}."

            )


        passed += 1


        print(

            f"PASS: {title or 'Missing title'} "

            f"-> {actual}"

        )


    print(

        f"Career classification tests passed: "

        f"{passed}/{len(cases)}"

    )

    print("No database changes made.")

    print("CAREER MATCHING TEST COMPLETED.")



if __name__ == "__main__":

    self_test()
