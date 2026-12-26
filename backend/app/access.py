"""Course access by department, used until real enrollment exists.

A student can take a course's quizzes when their department matches the
course's department, compared without regard to case.
"""

import re
from typing import Any


def department_filter(department: str | None) -> dict[str, Any] | None:
    """Return a case-insensitive MongoDB filter on department, or None if it is blank."""
    department = (department or "").strip()
    if not department:
        return None
    return {"department": {"$regex": f"^{re.escape(department)}$", "$options": "i"}}
