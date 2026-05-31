from core.config import settings
from fastapi import UploadFile
from pathlib import Path
import asyncio
import io
from core.schemas import ServiceResult

from modules.ai_automation.output_perser_schema import CandidateBase,CompareResumeWithJD
from modules.ai_automation.output_perser_schema import AIInterviewQuestions , AIScoredAnswers
from dependencies.logger import Logger
from modules.ai_automation.prompt import AI_INTERVIEW_QUESTIONS_PROMPT , AI_SCORE_PROMPT
from core.ai_provider import (
    get_ai_service,
)

from core.responses import ErrorMessage

logger = Logger(name="ExtractData", level="INFO")

_MODEL = settings.GEN_AI_MODEL_NAME
_MODEL_FLASH = settings.GEN_AI_MODEL_NAME_FLASH

async def extract_data(file_bytes: bytes, prompt: str):
    """
    Extract candidate data from PDF resume using AI.
    Falls back to OpenAI if Gemini quota is exhausted.
    """
    ai_service = get_ai_service()

    result = ai_service.generate(
        prompt=prompt,
        model=_MODEL,
        response_schema=CandidateBase,
        file_bytes=file_bytes,
        file_mime_type="application/pdf"
    )

    if not result.success:
        logger.error(f"AI extraction failed: {result.error}")
        return None

    logger.info(f"Data extracted successfully using {result.provider}")
    return result.data


async def compare_resume_with_jd_gemini(file_bytes: bytes, prompt: str):
    """
    Compare resume with job description using AI.
    Falls back to OpenAI if Gemini quota is exhausted.
    """
    ai_service = get_ai_service()

    result = ai_service.generate(
        prompt=prompt,
        model=_MODEL,
        response_schema=CompareResumeWithJD,
        file_bytes=file_bytes,
        file_mime_type="application/pdf"
    )

    if not result.success:
        logger.error(f"Resume comparison failed: {result.error}")
        return None

    logger.info(f"Resume compared successfully using {result.provider}")
    return result.data




async def generate_ai_interview_questions(job_details: str, language: str):
    """
    Generate AI interview questions for a job.
    Falls back to OpenAI if Gemini quota is exhausted.
    """
    prompt = AI_INTERVIEW_QUESTIONS_PROMPT.format(job_details=job_details, language=language)

    ai_service = get_ai_service()
    result = ai_service.generate(
        prompt=prompt,
        model=_MODEL,
        response_schema=AIInterviewQuestions
    )

    if not result.success:
        logger.error(f"Interview question generation failed: {result.error}")
        raise ValueError(ErrorMessage.AI_INTERVIEW_UNAVAILABLE)

    data = result.data
    if not data or not data.get("interview_questions"):
        raise ValueError(ErrorMessage.AI_INTERVIEW_QUESTION_GENERATION_FAILED)

    logger.info(f"Interview questions generated using {result.provider}")
    return data




async def score_ai_interview_answer(language: str, question: str, answer: str) -> AIScoredAnswers:
    """
    Score an interview answer using AI.
    Falls back to OpenAI if Gemini quota is exhausted.
    """
    prompt = AI_SCORE_PROMPT.format(
        language=language,
        question=question,
        answer=answer
    )

    ai_service = get_ai_service()
    result = ai_service.generate(
        prompt=prompt,
        model=_MODEL,
        response_schema=AIScoredAnswers
    )

    if not result.success:
        logger.error(f"Answer scoring failed: {result.error}")
        raise ValueError(ErrorMessage.AI_INTERVIEW_UNAVAILABLE)

    logger.info(f"Answer scored using {result.provider}")
    return result.data




import json
import re
from modules.ai_automation.output_perser_schema import InterviewAnswerResponse
from modules.ai_automation.prompt import ANSWER_PROMPT
from typing import Optional



def evaluate_audio_answer(question_text: str, audio_bytes: bytes) -> Optional[InterviewAnswerResponse]:
    """
    Evaluate audio answer using AI.
    Note: Audio evaluation only works with Gemini as OpenAI doesn't support audio input.
    Returns InterviewAnswerResponse or None if processing fails.
    """
    ai_service = get_ai_service()

    result = ai_service.generate(
        prompt=ANSWER_PROMPT,
        model=_MODEL_FLASH,
        audio_bytes=audio_bytes,
        audio_mime_type="audio/mp3"
    )

    if not result.success:
        logger.error(f"Audio evaluation failed: {result.error}")
        return None

    # Parse the response
    raw_text = result.raw_text or ""
    cleaned_text = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.MULTILINE)

    try:
        data = json.loads(cleaned_text)
    except json.JSONDecodeError:
        logger.error("Failed to parse audio evaluation response as JSON")
        return None

    logger.info(f"Audio answer evaluated using {result.provider}")
    return InterviewAnswerResponse(
        question=question_text,
        answer_transcription=data.get("transcript"),
        answer_score=float(data.get("correctness_score")) if data.get("correctness_score") else None,
        communication_score=float(data.get("communication_score")) if data.get("communication_score") else None,
        ai_remarks=data.get("remarks")
    )
