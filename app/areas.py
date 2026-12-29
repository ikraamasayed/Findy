"""The fixed list of Mumbai areas a case can be posted in.

Why a fixed list instead of a map or a geocoder: a geocoder needs an API key
and a network call, and the public page only ever shows the area name anyway.
A list of names keeps the data small, makes search exact, and costs nothing.
See DECISIONS.md.
"""

AREAS = [
    "Andheri East", "Andheri West", "Bandra East", "Bandra West", "Borivali",
    "Byculla", "Chembur", "Colaba", "Dadar", "Dahisar", "Dharavi",
    "Fort", "Ghatkopar", "Goregaon", "Jogeshwari", "Juhu", "Kandivali",
    "Khar", "Kurla", "Lower Parel", "Malad", "Matunga", "Mulund",
    "Navi Mumbai", "Powai", "Prabhadevi", "Santacruz", "Sewri", "Sion",
    "Thane", "Vasai", "Vashi", "Versova", "Vikhroli", "Vile Parle", "Worli",
]

# Short codes used to build the human-readable case code, e.g. BAN-004.
AREA_CODES = {
    "Andheri East": "AND-E", "Andheri West": "AND", "Bandra East": "BAN-E",
    "Bandra West": "BAN", "Borivali": "BOR", "Byculla": "BYC",
    "Chembur": "CHE", "Colaba": "COL", "Dadar": "DAD", "Dahisar": "DAH",
    "Dharavi": "DHA", "Fort": "FOR", "Ghatkopar": "GHA", "Goregaon": "GOR",
    "Jogeshwari": "JOG", "Juhu": "JUH", "Kandivali": "KAN", "Khar": "KHA",
    "Kurla": "KUR", "Lower Parel": "LOW", "Malad": "MAL", "Matunga": "MAT",
    "Mulund": "MUL", "Navi Mumbai": "NAV", "Powai": "POW",
    "Prabhadevi": "PRA", "Santacruz": "SAN", "Sewri": "SEW", "Sion": "SIO",
    "Thane": "THA", "Vasai": "VAS", "Vashi": "VSH", "Versova": "VER",
    "Vikhroli": "VIK", "Vile Parle": "VIL", "Worli": "WOR",
}


def code_for(area: str) -> str:
    """The three-to-five letter code for an area, or 'PET' if it is unknown."""
    return AREA_CODES.get(area, "PET")


def is_known(area: str) -> bool:
    return area in AREAS
