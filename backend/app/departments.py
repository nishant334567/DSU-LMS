"""The departments that students, faculty and courses can belong to."""

DEPARTMENTS = ("CSE", "ECE", "EEE", "MECH", "CIVIL", "AI & DS")
_BY_LOWER = {dept.lower(): dept for dept in DEPARTMENTS}


def normalize_department(value: str) -> str:
    """Return the department's canonical spelling, or raise ValueError if it is unknown."""
    canonical = _BY_LOWER.get(value.strip().lower())
    if canonical is None:
        raise ValueError(f"Department must be one of: {', '.join(DEPARTMENTS)}")
    return canonical
