# modules/ai_automation/create_jd.py

import json
from core.config import settings
from modules.ai_automation.prompt import JD_CREATION_PROMPT
from core.ai_provider import get_ai_service
from core.responses import ErrorMessage
from dependencies.logger import Logger

logger = Logger(name="CreateJD", level="INFO")


def generate_jd_from_text(text: str, language: str) -> dict:
    """
    Generate job description from user text using AI.
    Falls back to OpenAI if Gemini quota is exhausted.
    Raises ValueError with user-friendly message if both providers fail.
    """
    prompt = JD_CREATION_PROMPT.format(text=text, language=language)

    ai_service = get_ai_service()
    result = ai_service.generate(
        prompt=prompt,
        model=settings.GEN_AI_MODEL_NAME
    )

    if not result.success:
        logger.error(f"JD generation failed: {result.error}")
        raise ValueError(ErrorMessage.AI_JD_UNAVAILABLE)

    # Parse the response
    content = result.raw_text or ""

    try:
        data = json.loads(content)
        logger.info(f"JD generated successfully using {result.provider}")
        return data
    except json.JSONDecodeError:
        # Try to extract JSON from markdown blocks
        if "```" in content:
            try:
                fenced = content.split("```")[1]
                if fenced.lower().startswith("json"):
                    fenced = fenced.split("\n", 1)[1]
                data = json.loads(fenced)
                logger.info(f"JD generated successfully using {result.provider}")
                return data
            except Exception:
                pass

        logger.error("Failed to parse JD response as JSON")
        raise ValueError(ErrorMessage.AI_JD_UNAVAILABLE)
