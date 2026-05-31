import logging

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from core.config import settings, google_gemini_api_keys_from
from modules.ai_automation.extract_data import CandidateBase
from langchain.chat_models import init_chat_model
import os
import base64
from core.ai_provider import should_retry_gemini_with_backup_key

_gemini_keys = google_gemini_api_keys_from(settings)
if _gemini_keys:
    os.environ["GOOGLE_API_KEY"] = _gemini_keys[0]

logger = logging.getLogger(__name__)


# Multimodal invocation with gemini-pro-vision
def test_multimodal_invocation(base64_data: str,prompt:str):
    keys = google_gemini_api_keys_from(settings)
    if not keys:
        raise ValueError("Gemini API key not configured")

    convert_base64_to_bytes=base64.b64decode(base64_data)
    message = HumanMessage(
        content=[
            {
                "type": "text",
                "text": prompt,                
            },
            {
                "type": "media",   
                "mime_type": "application/pdf",
                "data": convert_base64_to_bytes,
            }
        ]
    )

    last_err = None
    for idx, api_key in enumerate(keys):
        os.environ["GOOGLE_API_KEY"] = api_key
        try:
            llm = init_chat_model(model="gemini-2.5-flash-lite",model_provider="google_genai")
            structured_llm = llm.with_structured_output(schema=CandidateBase)
            result = structured_llm.invoke([message])
            logger.debug("Multimodal resume extraction completed")
            return result
        except Exception as e:
            last_err = e
            if idx + 1 < len(keys) and should_retry_gemini_with_backup_key(e):
                logger.warning("Multimodal resume extraction failed, trying alternate API key: %s", e)
                continue
            raise

    if last_err:
        raise last_err
    raise RuntimeError("Multimodal resume extraction failed")