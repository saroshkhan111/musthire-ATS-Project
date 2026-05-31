from .models import (
    CREATE_AI_INTERVIEW_QUESTIONS_TABLE,
    INSERT_AI_INTERVIEW_QUESTIONS_QUERY,
    GET_AI_INTERVIEW_QUESTIONS_QUERY,
    UPDATE_AI_INTERVIEW_QUESTIONS_QUERY,
    DELETE_AI_INTERVIEW_QUESTIONS_QUERY,
    GET_INTERVIEW_ANSWERS_QUERY,
)
from .schema import (
    CreateAiInterviewQuestionRequest,
    UpdateAiInterviewQuestionRequest,
)

from fastapi import HTTPException
from dependencies.logger import Logger
from core.schemas import ServiceResult
from db.postgresql import execute_db_action, async_execute_db_action
from core.responses import ErrorMessage
from modules.ai_automation.extract_data import score_ai_interview_answer
logger = Logger(name="AiInterviewCRUD", level="INFO")


def init_tables() -> None:
    """Initialize mh_ai_interview_questions table if not exists."""
    res = execute_db_action(CREATE_AI_INTERVIEW_QUESTIONS_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("mh_ai_interview_questions table verified or created successfully.")

# =================================================================================================
import uuid

async def update_ai_interview_questions(application_id: str, request: UpdateAiInterviewQuestionRequest) -> ServiceResult:
    """Update AI interview questions for a specific application."""
    try:
        params = (request.answer, request.score, request.ai_remarks, application_id)
        res = await async_execute_db_action(UPDATE_AI_INTERVIEW_QUESTIONS_QUERY, params, commit=True, ServiceResult=ServiceResult)
        if not res.success:
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
        return ServiceResult(success=True, message="AI interview questions updated successfully", data=res.data)

    except HTTPException:  
        raise              
    except Exception as e:  
        logger.error(f"Error updating AI interview questions: {e}")
        return ServiceResult(success=False, message=ErrorMessage.INTERNAL_ERROR)
async def delete_ai_interview_questions(application_id: str) -> ServiceResult:
    """Delete AI interview questions for a specific application."""
    try:
        res = await async_execute_db_action(DELETE_AI_INTERVIEW_QUESTIONS_QUERY, (application_id,), commit=True, ServiceResult=ServiceResult)
        if not res.success:
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
        return ServiceResult(success=True, message="AI interview questions deleted successfully", data=res.data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting AI interview questions: {e}")
        return ServiceResult(success=False, message=ErrorMessage.INTERNAL_ERROR)

# ======================================================================================

import random
from .models import RANDOM_QUESTION

async def get_random_ai_interview_questions(job_id: str) -> ServiceResult:
    """Get 2 easy, 2 medium, 1 difficult AI interview question randomly."""
    try:
        res = await async_execute_db_action(
            RANDOM_QUESTION,
            (job_id,),
            fetchall=True,
            ServiceResult=ServiceResult
        )

        if not res.success:
            raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)

        if not res.data:
            return ServiceResult(success=False, message="Job not found with the provided job_id", data=[])

        # Access questions directly from dict
        all_questions = res.data[0].get("ai_interview_questions")
        
        # Check if ai_interview_questions is NULL or empty
        if not all_questions:
            return ServiceResult(
                success=False, 
                message=ErrorMessage.AI_INTERVIEW_QUESTIONS_NOT_CONFIGURED,
                data=[]
            )

        # Filter by difficulty
        easy = [q for q in all_questions if q.get("difficulty") == "easy"]
        medium = [q for q in all_questions if q.get("difficulty") == "medium"]
        difficult = [q for q in all_questions if q.get("difficulty") == "difficult"]

        selected = []
        if len(easy) >= 2:
            selected.extend(random.sample(easy, 2))
        else:
            selected.extend(easy)

        if len(medium) >= 2:
            selected.extend(random.sample(medium, 2))
        else:
            selected.extend(medium)

        if len(difficult) >= 1:
            selected.extend(random.sample(difficult, 1))
        elif difficult:
            selected.extend(difficult)

        random.shuffle(selected)

        return ServiceResult(
            success=True,
            message="Random AI interview questions fetched successfully",
            data=selected
        )
    except HTTPException: 
        raise
    except Exception as e:  
        logger.error(f"Error getting random AI interview questions: {e}")
        return ServiceResult(success=False, message=ErrorMessage.INTERNAL_ERROR, data=[])

# ============================================================================

import uuid
from datetime import datetime
from modules.ai_automation.extract_data import evaluate_audio_answer  
from db.postgresql import execute_db_action, async_execute_db_action
from modules.utils.s3_upload import S3UploadService  
from modules.ai_interview.models import INSERT_AI_INTERVIEW_ANSWER
from modules.ai_interview.schema import InterviewAnswerResponse

async def create_ai_interview_answer(
    application_id: str,
    interview_id: str,
    question: str,
    difficulty: str,
    audio_bytes: bytes
) -> ServiceResult:

    try:

        ai_response = evaluate_audio_answer(question, audio_bytes)
        
        # Convert scores safely
        answer_score = float(ai_response.answer_score) if ai_response.answer_score is not None else None
        communication_score = float(ai_response.communication_score) if ai_response.communication_score is not None else None

        # IDs & timestamps
        record_id = str(uuid.uuid4())
        created_at = datetime.utcnow()

        # Upload audio to S3
        s3_service = S3UploadService()
        answer_url = await s3_service.upload_audio(
            audio_bytes=audio_bytes,
            application_id=application_id,
            interview_id=interview_id,
            audio_id=record_id
        )

        params = (
            record_id,
            application_id,
            interview_id,
            question,
            difficulty,
            ai_response.answer_transcription,
            answer_url,
            ai_response.answer_score,
            ai_response.communication_score,
            ai_response.ai_remarks,
            created_at
        )

        # Insert DB record
        res = await async_execute_db_action(INSERT_AI_INTERVIEW_ANSWER, params, commit=True, ServiceResult=ServiceResult)
        if not res.success:
            return ServiceResult(success=False, message=res.message)

        try:

            result = {
            "id": record_id,
            "question": question,
            "difficulty": difficulty,
            "answer_transcription": ai_response.answer_transcription,
            "answer_url": answer_url,
            "answer_score": answer_score,
            "communication_score": communication_score,
            "ai_remarks": ai_response.ai_remarks,
            "created_at": created_at,
                                    }
        except TypeError as te:
            if "'NoneType' object is not callable" in str(te):
                
                response_data = None
            else:
                raise te  # re-raise any other TypeError

        return ServiceResult(
            success=True,
            message="AI answer scored and saved",
            data=ai_response
        )

    except HTTPException: 
        raise
    except Exception as e:  
        logger.error(f"Error creating AI interview answer: {e}")
        return ServiceResult(success=False, message=ErrorMessage.INTERNAL_ERROR)




async def get_interview_scores(application_id: str, interview_id: str) -> ServiceResult:
    """Get interview answers and calculate weighted scores including transcript and audio URL."""
    try:
        res = await async_execute_db_action(
            GET_INTERVIEW_ANSWERS_QUERY,
            (application_id, interview_id),
            fetchall=True,
            ServiceResult=ServiceResult,
        )

        if not res.success:
            return ServiceResult(success=False, message=res.message)

        if not res.data:
            return ServiceResult(
                success=False,
                message=ErrorMessage.RESOURCE_NOT_FOUND,
                data=None,
            )

        total_weighted_score = 0.0
        total_communication_score = 0.0
        answers = []

        for answer in res.data:
            difficulty = (answer.get("difficulty") or "").lower()
            answer_score = answer.get("answer_score")
            communication_score = answer.get("communication_score")
            answer_transcription = answer.get("answer_transcription")
            answer_url = answer.get("answer_url")
            ai_remarks = answer.get("ai_remarks")

            multiplier = 1
            if difficulty == "easy":
                multiplier = 1
            elif difficulty == "medium":
                multiplier = 2
            elif difficulty in ("hard", "difficult"):
                multiplier = 3

            weighted_score = float(answer_score) * multiplier if answer_score is not None else 0.0
            total_weighted_score += weighted_score

            if communication_score is not None:
                total_communication_score += float(communication_score)

            answers.append(
                {
                    "id": str(answer.get("id")),
                    "question": answer.get("question"),
                    "difficulty": answer.get("difficulty"),
                    "answer_score": answer_score,
                    "communication_score": communication_score,
                    "answer_transcription": answer_transcription,
                    "answer_url": answer_url,
                    "ai_remarks": ai_remarks,
                    "weighted_score": weighted_score,
                }
            )

        avg_communication_score = total_communication_score / 5 if total_communication_score > 0 else 0.0

        # Percentages: weighted out of 90, communication out of 10
        max_weighted_score = 90.0
        max_communication_score = 10.0
        weighted_percentage = (
            (total_weighted_score / max_weighted_score) * 100  if max_weighted_score > 0 else 0.0
        )
        communication_percentage = (
            (avg_communication_score / max_communication_score) * 100 if max_communication_score > 0 else 0.0
        )
        total_percentage = weighted_percentage + (communication_percentage) /10

        result_data = {
            "total_weighted_score": total_weighted_score,
            "communication_score": avg_communication_score,
            "weighted_percentage_out_of_90": weighted_percentage,
            "communication_percentage_out_of_10": communication_percentage,
            "total_percentage_out_of_100": total_percentage,
            "answers": answers,
        }

        return ServiceResult(
            success=True,
            message="Interview scores calculated successfully",
            data=result_data,
        )

    except HTTPException: 
        raise
    except Exception as e:  
        logger.error(f"Error calculating interview scores: {e}")
        return ServiceResult(
            success=False,
            message=ErrorMessage.INTERNAL_ERROR,
            data=None,
        )
