"""
Skills taxonomy for the resume parser (Member D).

PURE module: no database, no FastAPI. The taxonomy is a fixed, hand-written
list, so resume parsing is rule-based and predictable: a skill is "found" only
if the resume contains one of its listed names (aliases), as a whole token.

Rules for adding entries:
  * Keys are the canonical display names. Aliases are lowercase.
  * Do NOT add aliases that are also everyday English words or single letters
    ("go", "r", "c", "express", "excel", "spring"): they would match prose and
    give false positives. Use the unambiguous forms instead ("golang",
    "r programming", "express.js", "ms excel", "spring boot").
  * The canonical name itself (casefolded) is also searched for in resume text,
    except for the names in AMBIGUOUS_NAMES below, which are only found through
    their explicit aliases. Those names still resolve in canonical_skill(), so a
    company can pick "Go" from the list.
"""

SKILLS: dict[str, tuple[str, ...]] = {
    # --- languages ---
    "Python": ("python3", "python 3"),
    "Java": (),
    "JavaScript": ("js", "ecmascript", "es6"),
    "TypeScript": ("ts",),
    "C": ("c programming", "c language", "embedded c"),
    "C++": ("cpp", "c plus plus"),
    "C#": ("csharp", "c sharp"),
    "Go": ("golang",),
    "Rust": (),
    "Kotlin": (),
    "Swift": (),
    "PHP": (),
    "Ruby": (),
    "Dart": (),
    "R": ("r programming", "r language"),
    "MATLAB": (),
    "Scala": (),
    "Bash": ("shell scripting", "shell script"),
    "SQL": (),
    # --- web ---
    "HTML": ("html5",),
    "CSS": ("css3",),
    "React": ("react.js", "reactjs"),
    "Next.js": ("nextjs", "next js"),
    "Angular": ("angularjs", "angular.js"),
    "Vue.js": ("vue", "vuejs", "vue js"),
    "Node.js": ("nodejs", "node js"),
    "Express.js": ("expressjs", "express js"),
    "Tailwind CSS": ("tailwind", "tailwindcss"),
    "Bootstrap": (),
    "jQuery": (),
    "REST API": ("rest apis", "restful api", "restful apis"),
    "GraphQL": (),
    # --- backend frameworks ---
    "Django": (),
    "Flask": (),
    "FastAPI": ("fast api",),
    "Spring Boot": ("springboot", "spring framework"),
    ".NET": ("dotnet", "asp.net", ".net core"),
    "Laravel": (),
    # --- databases ---
    "MySQL": (),
    "PostgreSQL": ("postgres", "postgresql"),
    "MongoDB": ("mongo db", "mongo"),
    "Redis": (),
    "SQLite": (),
    "Oracle DB": ("oracle database", "oracle sql", "pl/sql"),
    "Firebase": (),
    # --- data / ML ---
    "Machine Learning": ("ml",),
    "Deep Learning": (),
    "NLP": ("natural language processing",),
    "Computer Vision": (),
    "Pandas": (),
    "NumPy": (),
    "scikit-learn": ("sklearn", "scikit learn"),
    "TensorFlow": (),
    "PyTorch": (),
    "Power BI": ("powerbi",),
    "Tableau": (),
    "Microsoft Excel": ("ms excel", "excel formulas", "advanced excel"),
    "Data Analysis": ("data analytics",),
    # --- cloud / devops ---
    "AWS": ("amazon web services",),
    "Azure": ("microsoft azure",),
    "GCP": ("google cloud", "google cloud platform"),
    "Docker": (),
    "Kubernetes": ("k8s",),
    "Git": (),
    "GitHub": (),
    "Linux": (),
    "CI/CD": ("ci cd", "continuous integration"),
    "Jenkins": (),
    "Terraform": (),
    # --- mobile ---
    "Android": ("android development", "android studio"),
    "Flutter": (),
    "React Native": (),
    # --- core CS ---
    "Data Structures": ("data structure", "dsa"),
    "Algorithms": (),
    "Object-Oriented Programming": ("oop", "oops", "object oriented programming"),
    "Operating Systems": (),
    "Computer Networks": ("computer networking",),
    "DBMS": ("database management systems", "database management system"),
    # --- other ---
    "Figma": (),
    "Selenium": (),
    "Agile": ("scrum",),
    "Verilog": (),
    "Embedded Systems": (),
    "IoT": ("internet of things",),
}


# Canonical names too short or too common to search for as plain words.
AMBIGUOUS_NAMES = frozenset({"C", "R", "Go"})


def _key(text: str) -> str:
    """Case-insensitive, whitespace-tolerant comparison key."""
    return " ".join(str(text).split()).casefold()


def _build_alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for canonical, aliases in SKILLS.items():
        for name in (canonical, *aliases):
            key = _key(name)
            owner = index.setdefault(key, canonical)
            if owner != canonical:  # two skills claiming one alias is a bug in this file
                raise ValueError("alias " + repr(name) + " belongs to both " + owner + " and " + canonical)
    return index


_ALIAS_INDEX = _build_alias_index()


def canonical_skill(name: str) -> str | None:
    """Map a skill name or alias (any case, extra spaces) to its canonical name,
    or None if it is not in the taxonomy."""
    return _ALIAS_INDEX.get(_key(name))


def all_skill_names() -> list[str]:
    """Every canonical skill name, sorted case-insensitively (for pickers)."""
    return sorted(SKILLS, key=str.casefold)


def text_aliases(canonical: str) -> list[str]:
    """Every spelling to look for in resume text for one skill (casefolded)."""
    names = list(SKILLS[canonical])
    if canonical not in AMBIGUOUS_NAMES:
        names.append(canonical)
    return sorted({_key(n) for n in names}, key=lambda n: (-len(n), n))
