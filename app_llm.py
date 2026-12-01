import re

import httpx2
from openai import OpenAI

from app_config import (
    CHAT_MODEL,
    PROXYAPI_API_KEY,
    PROXYAPI_BASE_URL,
)
from app_prompts import SYSTEM_PROMPT

DOSAGE_VALUE_PATTERNS = (
    re.compile(
        r"(?<!\w)\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?"
        r"\s*(?:мг|мл|г|мкг|единиц\w*|mg|ml|g|mcg|units?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"(?<!\w)\d+(?:[.,]\d+)?\s*%"),
    re.compile(
        r"(?<!\w)\d+(?:\s*[-–]\s*\d+)?\s*"
        r"(?:таблет\w*|капсул\w*|tablets?|capsules?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<!\w)\d+(?:\s*[-–]\s*\d+)?\s+раз(?:а)?\s+(?:в|за)\s+"
        r"(?:день|сутки|неделю)\b",
        re.IGNORECASE,
    ),
)

client = OpenAI(
    api_key=PROXYAPI_API_KEY,
    base_url=PROXYAPI_BASE_URL,
    timeout=20.0,
    max_retries=0,
    http_client=httpx2.Client(trust_env=False),
)


def _redact_dosage_values(text: str) -> str:
    for pattern in DOSAGE_VALUE_PATTERNS:
        text = pattern.sub("[дозировка скрыта]", text)
    return text


def generate_answer(question: str, context: list[dict]) -> str:
    context_text = "\n\n---\n\n".join(
        [
            f"Источник: {item['source']}\n\n{_redact_dosage_values(item['text'])}"
            for item in context
        ]
    )

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Вопрос:\n{question}\n\nКонтекст из базы знаний:\n{context_text}",
            },
        ],
        temperature=0.1,
        max_tokens=800,
    )

    return response.choices[0].message.content