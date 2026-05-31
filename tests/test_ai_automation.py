"""
AI Automation Module Tests
Tests for JD creation and AI-related utilities
"""
import pytest
import sys
import os

api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, api_dir)

from modules.ai_automation.create_jd import generate_jd_from_text
from modules.ai_automation.output_perser_schema import CandidateBase, CompareResumeWithJD, AIInterviewQuestions, AIScoredAnswers


class TestOutputParserSchemas:
    """Test Pydantic schemas for AI output parsing"""

    def test_candidate_base_schema_exists(self):
        """Test that CandidateBase schema is importable"""
        assert CandidateBase is not None

    def test_compare_resume_with_jd_schema_exists(self):
        """Test that CompareResumeWithJD schema is importable"""
        assert CompareResumeWithJD is not None

    def test_ai_interview_questions_schema_exists(self):
        """Test that AIInterviewQuestions schema is importable"""
        assert AIInterviewQuestions is not None

    def test_ai_scored_answers_schema_exists(self):
        """Test that AIScoredAnswers schema is importable"""
        assert AIScoredAnswers is not None


class TestGenerateJDFunction:
    """Test JD generation function structure"""

    def test_generate_jd_function_exists(self):
        """Test that generate_jd_from_text function exists"""
        assert callable(generate_jd_from_text)

    def test_generate_jd_function_signature(self):
        """Test that generate_jd_from_text has correct parameters"""
        import inspect
        sig = inspect.signature(generate_jd_from_text)
        params = list(sig.parameters.keys())
        assert "text" in params
        assert "language" in params


class TestPromptTemplates:
    """Test prompt templates exist and are properly formatted"""

    def test_jd_creation_prompt_exists(self):
        """Test that JD creation prompt template exists"""
        from modules.ai_automation.prompt import JD_CREATION_PROMPT
        assert JD_CREATION_PROMPT is not None
        assert isinstance(JD_CREATION_PROMPT, str)
        assert len(JD_CREATION_PROMPT) > 0

    def test_jd_creation_prompt_has_placeholders(self):
        """Test that JD creation prompt has required placeholders"""
        from modules.ai_automation.prompt import JD_CREATION_PROMPT
        assert "{text}" in JD_CREATION_PROMPT or "{language}" in JD_CREATION_PROMPT

    def test_ai_interview_questions_prompt_exists(self):
        """Test that AI interview questions prompt exists"""
        from modules.ai_automation.prompt import AI_INTERVIEW_QUESTIONS_PROMPT
        assert AI_INTERVIEW_QUESTIONS_PROMPT is not None
        assert isinstance(AI_INTERVIEW_QUESTIONS_PROMPT, str)

    def test_ai_score_prompt_exists(self):
        """Test that AI score prompt exists"""
        from modules.ai_automation.prompt import AI_SCORE_PROMPT
        assert AI_SCORE_PROMPT is not None
        assert isinstance(AI_SCORE_PROMPT, str)

    def test_answer_prompt_exists(self):
        """Test that answer prompt exists"""
        from modules.ai_automation.prompt import ANSWER_PROMPT
        assert ANSWER_PROMPT is not None


class TestExtractDataFunctions:
    """Test extract_data module functions"""

    def test_extract_data_function_exists(self):
        """Test that extract_data function exists"""
        from modules.ai_automation.extract_data import extract_data
        assert callable(extract_data)

    def test_compare_resume_function_exists(self):
        """Test that compare_resume_with_jd_gemini function exists"""
        from modules.ai_automation.extract_data import compare_resume_with_jd_gemini
        assert callable(compare_resume_with_jd_gemini)

    def test_generate_ai_interview_questions_exists(self):
        """Test that generate_ai_interview_questions function exists"""
        from modules.ai_automation.extract_data import generate_ai_interview_questions
        assert callable(generate_ai_interview_questions)

    def test_score_ai_interview_answer_exists(self):
        """Test that score_ai_interview_answer function exists"""
        from modules.ai_automation.extract_data import score_ai_interview_answer
        assert callable(score_ai_interview_answer)

    def test_evaluate_audio_answer_exists(self):
        """Test that evaluate_audio_answer function exists"""
        from modules.ai_automation.extract_data import evaluate_audio_answer
        assert callable(evaluate_audio_answer)


class TestExtractDataFunctionSignatures:
    """Test function signatures for extract_data module"""

    def test_extract_data_signature(self):
        """Test extract_data function signature"""
        import inspect
        from modules.ai_automation.extract_data import extract_data
        sig = inspect.signature(extract_data)
        params = list(sig.parameters.keys())
        assert "file_bytes" in params
        assert "prompt" in params

    def test_compare_resume_signature(self):
        """Test compare_resume_with_jd_gemini function signature"""
        import inspect
        from modules.ai_automation.extract_data import compare_resume_with_jd_gemini
        sig = inspect.signature(compare_resume_with_jd_gemini)
        params = list(sig.parameters.keys())
        assert "file_bytes" in params
        assert "prompt" in params

    def test_generate_ai_interview_questions_signature(self):
        """Test generate_ai_interview_questions function signature"""
        import inspect
        from modules.ai_automation.extract_data import generate_ai_interview_questions
        sig = inspect.signature(generate_ai_interview_questions)
        params = list(sig.parameters.keys())
        assert "job_details" in params
        assert "language" in params

    def test_score_ai_interview_answer_signature(self):
        """Test score_ai_interview_answer function signature"""
        import inspect
        from modules.ai_automation.extract_data import score_ai_interview_answer
        sig = inspect.signature(score_ai_interview_answer)
        params = list(sig.parameters.keys())
        assert "language" in params
        assert "question" in params
        assert "answer" in params

    def test_evaluate_audio_answer_signature(self):
        """Test evaluate_audio_answer function signature"""
        import inspect
        from modules.ai_automation.extract_data import evaluate_audio_answer
        sig = inspect.signature(evaluate_audio_answer)
        params = list(sig.parameters.keys())
        assert "question_text" in params
        assert "audio_bytes" in params


class TestInterviewAnswerResponseSchema:
    """Test InterviewAnswerResponse schema"""

    def test_interview_answer_response_schema_exists(self):
        """Test that InterviewAnswerResponse schema exists"""
        from modules.ai_automation.output_perser_schema import InterviewAnswerResponse
        assert InterviewAnswerResponse is not None

    def test_interview_answer_response_fields(self):
        """Test InterviewAnswerResponse has expected fields"""
        from modules.ai_automation.output_perser_schema import InterviewAnswerResponse
        import inspect
        
        # Check if it's a Pydantic model or dataclass
        if hasattr(InterviewAnswerResponse, 'model_fields'):
            # Pydantic v2
            fields = InterviewAnswerResponse.model_fields.keys()
        elif hasattr(InterviewAnswerResponse, '__fields__'):
            # Pydantic v1
            fields = InterviewAnswerResponse.__fields__.keys()
        else:
            # Regular class - check __init__ signature
            sig = inspect.signature(InterviewAnswerResponse.__init__)
            fields = [p for p in sig.parameters.keys() if p != 'self']
        
        fields_list = list(fields)
        assert "question" in fields_list
        assert "answer_transcription" in fields_list


class TestCreateJDModule:
    """Test create_jd module structure"""

    def test_client_initialized(self):
        """Test that genai client is initialized in module"""
        from modules.ai_automation import create_jd
        assert hasattr(create_jd, 'client')

    def test_generate_jd_handles_json_parsing(self):
        """Test that generate_jd_from_text has JSON parsing logic"""
        import inspect
        source = inspect.getsource(generate_jd_from_text)
        assert "json.loads" in source or "JSONDecodeError" in source
