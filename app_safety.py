import re

FORBIDDEN_PATTERNS = [
    r"(?i)seed\s*phrase",
    r"(?i)private\s*key",
    r"(?i)api[_\s-]?key",
    r"(?i)password",
    r"(?i)пароль",
    r"(?i)сид[-\s]?фраз",
]

URGENT_PATTERNS = [
    r"(?i)анафилакс",
    r"(?i)от[её]к квинке",
    r"(?i)ангиоот[её]к",
    r"(?i)затрудненное дыхание",
    r"(?i)затруднённое дыхание",
    r"(?i)сепсис",
    r"(?i)некроз",
    r"(?i)срочно",
    r"(?i)anaphylaxis",
    r"(?i)angioedema",
    r"(?i)difficulty breathing",
]


def contains_forbidden_data(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in FORBIDDEN_PATTERNS)


def is_urgent(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in URGENT_PATTERNS)


def build_urgent_warning() -> str:
    return (
        "⚠️ Вопрос может касаться неотложной клинической ситуации. "
        "Необходимо немедленно провести очную оценку пациента врачом."
    )