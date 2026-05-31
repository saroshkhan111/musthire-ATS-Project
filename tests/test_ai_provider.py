"""
AI Provider Fallback Mechanism Tests
Tests for Gemini to OpenAI fallback, error handling, and user-friendly messages
"""
import pytest
import sys
import os
from unittest.mock import Mock, patch, MagicMock

api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, api_dir)

from core.ai_provider import (
    AIService,
    AIResponse,
    AIProvider,
    is_quota_error,
    should_retry_gemini_with_backup_key,
    get_ai_service,
    QUOTA_ERROR_PATTERNS
)
from core.responses import ErrorMessage

AI_UNAVAILABLE_MESSAGE = ErrorMessage.AI_UNAVAILABLE
AI_JD_UNAVAILABLE_MESSAGE = ErrorMessage.AI_JD_UNAVAILABLE
AI_INTERVIEW_UNAVAILABLE_MESSAGE = ErrorMessage.AI_INTERVIEW_UNAVAILABLE


class TestQuotaErrorDetection:
    """Test quota and rate limit error detection"""

    def test_detects_429_error(self):
        """Test detection of HTTP 429 errors"""
        error = Exception("Error 429: Too Many Requests")
        assert is_quota_error(error) is True

    def test_detects_quota_exceeded(self):
        """Test detection of quota exceeded messages"""
        error = Exception("Quota exceeded for this API key")
        assert is_quota_error(error) is True

    def test_detects_rate_limit(self):
        """Test detection of rate limit errors"""
        error = Exception("Rate limit reached. Please slow down.")
        assert is_quota_error(error) is True

    def test_detects_resource_exhausted(self):
        """Test detection of resource exhausted errors"""
        error = Exception("RESOURCE_EXHAUSTED: Quota exceeded")
        assert is_quota_error(error) is True

    def test_ignores_other_errors(self):
        """Test that non-quota errors are not detected as quota errors"""
        error = Exception("Invalid API key provided")
        assert is_quota_error(error) is False

    def test_ignores_network_errors(self):
        """Test that network errors are not detected as quota errors"""
        error = Exception("Connection timeout")
        assert is_quota_error(error) is False


class TestBackupGoogleKeyRetry:
    def test_backup_retry_on_quota(self):
        assert should_retry_gemini_with_backup_key(Exception("429 quota exceeded")) is True

    def test_backup_retry_not_on_random_error(self):
        assert should_retry_gemini_with_backup_key(Exception("Connection timeout")) is False


class TestAIResponse:
    """Test AIResponse dataclass"""

    def test_success_response(self):
        """Test creating a successful response"""
        response = AIResponse(
            success=True,
            data={"result": "test"},
            provider="gemini"
        )
        assert response.success is True
        assert response.data == {"result": "test"}
        assert response.provider == "gemini"
        assert response.error is None

    def test_error_response(self):
        """Test creating an error response"""
        response = AIResponse(
            success=False,
            error="API call failed",
            provider="openai"
        )
        assert response.success is False
        assert response.error == "API call failed"
        assert response.data is None


class TestAIServiceInitialization:
    """Test AIService initialization"""

    @patch('core.ai_provider.settings')
    def test_initializes_with_gemini_key(self, mock_settings):
        """Test service initializes Gemini client when key is provided"""
        mock_settings.GOOGLE_API_KEY = "test-gemini-key"
        mock_settings.GOOGLE_API_KEY2 = ""
        mock_settings.OPENAI_API_KEY = ""
        mock_settings.AI_PRIMARY_PROVIDER = "gemini"
        mock_settings.AI_FALLBACK_ENABLED = True
        mock_settings.GEN_AI_MODEL_NAME = "gemini-2.5-flash-lite"
        mock_settings.OPENAI_MODEL_NAME = "gpt-4o-mini"

        with patch('core.ai_provider.genai.Client') as mock_genai:
            service = AIService()
            mock_genai.assert_called_once_with(api_key="test-gemini-key")

    @patch('core.ai_provider.settings')
    def test_initializes_with_openai_key(self, mock_settings):
        """Test service initializes OpenAI client when key is provided"""
        mock_settings.GOOGLE_API_KEY = ""
        mock_settings.GOOGLE_API_KEY2 = ""
        mock_settings.OPENAI_API_KEY = "test-openai-key"
        mock_settings.AI_PRIMARY_PROVIDER = "openai"
        mock_settings.AI_FALLBACK_ENABLED = True

        with patch('core.ai_provider.openai.OpenAI') as mock_openai:
            service = AIService()
            mock_openai.assert_called_once_with(api_key="test-openai-key")


class TestAIServiceFallback:
    """Test fallback mechanism from Gemini to OpenAI"""

    @patch('core.ai_provider.settings')
    def test_fallback_on_quota_error(self, mock_settings):
        """Test that service falls back to OpenAI on Gemini quota error"""
        mock_settings.GOOGLE_API_KEY = "test-gemini-key"
        mock_settings.GOOGLE_API_KEY2 = ""
        mock_settings.OPENAI_API_KEY = "test-openai-key"
        mock_settings.AI_PRIMARY_PROVIDER = "gemini"
        mock_settings.AI_FALLBACK_ENABLED = True
        mock_settings.GEN_AI_MODEL_NAME = "gemini-2.5-flash-lite"
        mock_settings.OPENAI_MODEL_NAME = "gpt-4o-mini"

        with patch('core.ai_provider.genai.Client') as mock_genai, \
             patch('core.ai_provider.openai.OpenAI') as mock_openai:

            # Configure Gemini to raise quota error
            gemini_client = MagicMock()
            gemini_client.models.generate_content.side_effect = Exception("429 quota exceeded")
            mock_genai.return_value = gemini_client

            # Configure OpenAI to succeed
            openai_client = MagicMock()
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = '{"result": "success"}'
            openai_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = openai_client

            service = AIService()
            result = service.generate(prompt="Test prompt")

            # Verify OpenAI was called after Gemini failed
            assert openai_client.chat.completions.create.called

    @patch('core.ai_provider.settings')
    def test_gemini_second_key_used_before_openai_fallback(self, mock_settings):
        """When GOOGLE_API_KEY2 is set, quota on first key retries Gemini before OpenAI."""
        mock_settings.GOOGLE_API_KEY = "gemini-key-1"
        mock_settings.GOOGLE_API_KEY2 = "gemini-key-2"
        mock_settings.OPENAI_API_KEY = "test-openai-key"
        mock_settings.AI_PRIMARY_PROVIDER = "gemini"
        mock_settings.AI_FALLBACK_ENABLED = True
        mock_settings.GEN_AI_MODEL_NAME = "gemini-2.5-flash-lite"
        mock_settings.OPENAI_MODEL_NAME = "gpt-4o-mini"

        with patch('core.ai_provider.genai.Client') as mock_genai, \
             patch('core.ai_provider.openai.OpenAI') as mock_openai:

            fail_client = MagicMock()
            fail_client.models.generate_content.side_effect = Exception("429 quota exceeded")
            ok_client = MagicMock()
            ok_response = MagicMock()
            ok_response.text = "ok from key 2"
            ok_client.models.generate_content.return_value = ok_response
            mock_genai.side_effect = [fail_client, ok_client]

            openai_client = MagicMock()
            mock_openai.return_value = openai_client

            service = AIService()
            result = service.generate(prompt="Test prompt")

            assert result.success is True
            assert result.provider == "gemini"
            assert mock_genai.call_count == 2
            assert not openai_client.chat.completions.create.called

    @patch('core.ai_provider.settings')
    def test_no_fallback_when_disabled(self, mock_settings):
        """Test that fallback is not used when disabled"""
        mock_settings.GOOGLE_API_KEY = "test-gemini-key"
        mock_settings.GOOGLE_API_KEY2 = ""
        mock_settings.OPENAI_API_KEY = "test-openai-key"
        mock_settings.AI_PRIMARY_PROVIDER = "gemini"
        mock_settings.AI_FALLBACK_ENABLED = False
        mock_settings.GEN_AI_MODEL_NAME = "gemini-2.5-flash-lite"
        mock_settings.OPENAI_MODEL_NAME = "gpt-4o-mini"

        with patch('core.ai_provider.genai.Client') as mock_genai, \
             patch('core.ai_provider.openai.OpenAI') as mock_openai:

            # Configure Gemini to raise quota error
            gemini_client = MagicMock()
            gemini_client.models.generate_content.side_effect = Exception("429 quota exceeded")
            mock_genai.return_value = gemini_client

            openai_client = MagicMock()
            mock_openai.return_value = openai_client

            service = AIService()
            result = service.generate(prompt="Test prompt")

            # Verify OpenAI was NOT called
            assert not openai_client.chat.completions.create.called
            assert result.success is False


class TestBothProvidersFail:
    """Test behavior when both providers fail"""

    @patch('core.ai_provider.settings')
    def test_returns_error_when_both_fail(self, mock_settings):
        """Test that appropriate error is returned when both providers fail"""
        mock_settings.GOOGLE_API_KEY = "test-gemini-key"
        mock_settings.GOOGLE_API_KEY2 = ""
        mock_settings.OPENAI_API_KEY = "test-openai-key"
        mock_settings.AI_PRIMARY_PROVIDER = "gemini"
        mock_settings.AI_FALLBACK_ENABLED = True
        mock_settings.GEN_AI_MODEL_NAME = "gemini-2.5-flash-lite"
        mock_settings.OPENAI_MODEL_NAME = "gpt-4o-mini"

        with patch('core.ai_provider.genai.Client') as mock_genai, \
             patch('core.ai_provider.openai.OpenAI') as mock_openai:

            # Configure Gemini to raise quota error
            gemini_client = MagicMock()
            gemini_client.models.generate_content.side_effect = Exception("429 quota exceeded")
            mock_genai.return_value = gemini_client

            # Configure OpenAI to also fail
            openai_client = MagicMock()
            openai_client.chat.completions.create.side_effect = Exception("OpenAI service error")
            mock_openai.return_value = openai_client

            service = AIService()
            result = service.generate(prompt="Test prompt")

            assert result.success is False
            assert result.error is not None


class TestUserFriendlyMessages:
    """Test user-friendly error messages"""

    def test_ai_unavailable_message_is_friendly(self):
        """Test that AI unavailable message is user-friendly"""
        assert "temporarily unavailable" in AI_UNAVAILABLE_MESSAGE.lower()
        assert "try again" in AI_UNAVAILABLE_MESSAGE.lower()

    def test_jd_unavailable_message_mentions_manual(self):
        """Test that JD unavailable message mentions manual creation"""
        assert "manual" in AI_JD_UNAVAILABLE_MESSAGE.lower()

    def test_interview_unavailable_message_is_polite(self):
        """Test that interview unavailable message is polite"""
        assert "temporarily" in AI_INTERVIEW_UNAVAILABLE_MESSAGE.lower()

    def test_messages_do_not_expose_technical_details(self):
        """Test that messages don't expose API errors or technical details"""
        messages = [
            AI_UNAVAILABLE_MESSAGE,
            AI_JD_UNAVAILABLE_MESSAGE,
            AI_INTERVIEW_UNAVAILABLE_MESSAGE
        ]
        technical_terms = ["api", "key", "token", "exception", "error code", "429", "500"]

        for message in messages:
            for term in technical_terms:
                assert term not in message.lower(), f"Message contains technical term: {term}"


class TestQuotaErrorPatterns:
    """Test quota error pattern matching"""

    def test_all_patterns_are_lowercase(self):
        """Test that all patterns are lowercase for case-insensitive matching"""
        for pattern in QUOTA_ERROR_PATTERNS:
            assert pattern == pattern.lower()

    def test_common_quota_errors_are_covered(self):
        """Test that common quota error patterns are included"""
        assert "429" in QUOTA_ERROR_PATTERNS
        assert "quota" in QUOTA_ERROR_PATTERNS
        assert "rate limit" in QUOTA_ERROR_PATTERNS


class TestConfigSettings:
    """Test that config settings for AI providers exist"""

    def test_openai_settings_exist(self):
        """Test that OpenAI settings are defined in config"""
        from core.config import settings
        assert hasattr(settings, 'OPENAI_API_KEY')
        assert hasattr(settings, 'OPENAI_MODEL_NAME')

    def test_fallback_settings_exist(self):
        """Test that fallback settings are defined in config"""
        from core.config import settings
        assert hasattr(settings, 'AI_PRIMARY_PROVIDER')
        assert hasattr(settings, 'AI_FALLBACK_ENABLED')

    def test_google_api_key2_setting_exists(self):
        from core.config import settings
        assert hasattr(settings, "GOOGLE_API_KEY2")

    def test_default_primary_provider(self):
        """Test that default primary provider is gemini"""
        from core.config import Settings
        default_settings = Settings()
        assert default_settings.AI_PRIMARY_PROVIDER == "gemini"

    def test_default_fallback_enabled(self):
        """AI_FALLBACK_ENABLED defaults to match Settings (off unless enabled in env)."""
        from core.config import Settings
        default_settings = Settings()
        assert default_settings.AI_FALLBACK_ENABLED is False


class TestSingletonPattern:
    """Test AIService singleton pattern"""

    def test_get_ai_service_returns_same_instance(self):
        """Test that get_ai_service returns the same instance"""
        with patch('core.ai_provider.settings') as mock_settings:
            mock_settings.GOOGLE_API_KEY = ""
            mock_settings.GOOGLE_API_KEY2 = ""
            mock_settings.OPENAI_API_KEY = ""

            # Reset singleton
            import core.ai_provider as ai_module
            ai_module._ai_service = None

            service1 = get_ai_service()
            service2 = get_ai_service()
            assert service1 is service2
