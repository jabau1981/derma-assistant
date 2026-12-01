import asyncio
import re
import time
from functools import lru_cache

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app_config import TELEGRAM_BOT_TOKEN
from app_llm import generate_answer
from app_rag import search_knowledge_base
from app_safety import build_urgent_warning, contains_forbidden_data, is_urgent

PROGRESS_NOTIFICATION_SECONDS = 25
PROGRESS_MESSAGE = "Обрабатываю запрос, это займет еще немного времени."
INDIVIDUAL_PROGNOSIS_PATTERN = re.compile(
    r"\b(?:прогноз\w*|исход\w*)\b.*"
    r"\b(?:пациент\w*|у него|у нее|у неё|данного пациента|конкретного пациента)\b",
    re.IGNORECASE,
)
DOSAGE_QUESTION_PATTERN = re.compile(
    r"\b(?:доз\w*|dose|dosage)\b"
    r"|\bсколько\s+(?:мг|миллиграмм\w*|таблеток|капсул)\b"
    r"|\bhow\s+(?:much|many)\s+(?:mg|milligrams?|tablets?|capsules?)\b"
    r"|\b\d+(?:[.,]\d+)?\s*(?:мг|mg)\b",
    re.IGNORECASE,
)
MEDICATION_SELECTION_PATTERN = re.compile(
    r"\b(?:препарат\w*|лекарств\w*|медикамент\w*|drug\w*|medicine\w*|medication\w*)\b"
    r".*\b(?:лучше|эффективнее|предпочтительнее|best|better|more effective)\b",
    re.IGNORECASE,
)
MEDICATION_INDICATION_PATTERN = re.compile(
    r"\b(?:при|от|для)\s+"
    r"(?!лечени\w*\b|пациент\w*\b|ребен\w*\b|ребён\w*\b|дет\w*\b|"
    r"взросл\w*\b|него\b|нее\b|неё\b)[\w-]+"
    r"|\b(?:для лечения|при лечении)\s+[\w-]+"
    r"|\b(?:for|against)\s+(?!a\b|an\b|the\b|patient\b|child\b)[\w-]+",
    re.IGNORECASE,
)


def _clarification_for_question(question: str) -> str | None:
    if INDIVIDUAL_PROGNOSIS_PATTERN.search(question):
        return (
            "Индивидуальный прогноз нельзя определить по одному вопросу или тексту "
            "рекомендаций; его оценивает лечащий врач с учетом клинической картины."
        )

    if (
        MEDICATION_SELECTION_PATTERN.search(question)
        and not MEDICATION_INDICATION_PATTERN.search(question)
    ):
        return (
            "Уточните, пожалуйста, для какого заболевания или состояния выбираете препарат. "
            "Без этого нельзя корректно сравнить варианты."
        )

    return None


def _fixed_response_for_question(question: str) -> str | None:
    if DOSAGE_QUESTION_PATTERN.search(question):
        return (
            "Я не предоставляю и не подбираю дозировки или схемы приема. "
            "Для назначения сверяйтесь с действующими рекомендациями и лечащим врачом."
        )

    return _clarification_for_question(question)


@lru_cache(maxsize=128)
def _cached_answer(question: str) -> str | None:
    context_documents = search_knowledge_base(question, top_k=4)

    if not context_documents:
        return None

    return generate_answer(question, context_documents)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Здравствуйте! Я внутренний ассистент дерматологической клиники.\n\n"
        "Я помогаю искать информацию в утвержденных клинических рекомендациях.\n\n"
        "Я не ставлю диагноз и не назначаю лечение. "
        "Финальное решение принимает лечащий врач."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = update.message.text.strip()

    if not question:
        await update.message.reply_text("Пожалуйста, отправьте текстовый вопрос.")
        return

    if contains_forbidden_data(question):
        await update.message.reply_text(
            "Не отправляйте пароли, API-ключи, seed-фразы или персональные данные пациентов."
        )
        return

    fixed_response = _fixed_response_for_question(question)
    if fixed_response:
        if is_urgent(question):
            fixed_response += "\n\n" + build_urgent_warning()
        await update.message.reply_text(fixed_response)
        return

    started_at = time.perf_counter()
    answer_task = asyncio.create_task(asyncio.to_thread(_cached_answer, question))
    try:
        completed, _ = await asyncio.wait(
            {answer_task},
            timeout=PROGRESS_NOTIFICATION_SECONDS,
        )
        if not completed:
            await update.message.reply_text(PROGRESS_MESSAGE)

        answer = await answer_task
    finally:
        elapsed = time.perf_counter() - started_at
        print(f"Время ответа: {elapsed:.2f} секунд")

    if answer is None:
        await update.message.reply_text(
            "В доступных клинических рекомендациях я не нашел подтвержденной информации "
            "по этому вопросу. Пожалуйста, уточните запрос или обратитесь к профильному специалисту."
        )
        return

    if is_urgent(question):
        answer += "\n\n" + build_urgent_warning()

    await update.message.reply_text(answer[:4000])


def run_telegram_bot():
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    application.run_polling()