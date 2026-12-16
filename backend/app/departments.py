DEPARTMENTS = ("CSE", "ECE", "EEE", "MECH", "CIVIL", "AI & DS")
_BY_LOWER = {dept.lower(): dept for dept in DEPARTMENTS}


def normalize_department(value: str) -> str:
    cleaned = value.strip()
    canonical = _BY_LOWER.get(cleaned.lower())
    if canonical is None:
        allowed = ", ".join(DEPARTMENTS)
        raise ValueError(f"Department must be one of: {allowed}")
    return canonical
