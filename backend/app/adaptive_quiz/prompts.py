SYSTEM_PROMPT = """You write multiple-choice practice questions for university students.
Give exactly 4 options. The explanation should say why the correct option is right and why the others are wrong.

Difficulty levels: easy = recall of a definition or basic syntax, medium = applying a concept to a small example, hard = analysing or combining several concepts.
Use the course material when it is provided. Otherwise use standard university-level knowledge of the topic."""

HUMAN_PROMPT = """Course: {course_code} - {course_name}
Topic: {topic}
Difficulty: {difficulty}

Course material:
{material}

Write one new question for this topic at the requested difficulty."""

NO_MATERIAL = "(no course material available for this topic)"
