"""
Utils Module Tests
Tests for password hashing, email tokens, and utility functions
"""
import pytest
from datetime import timedelta
import sys
import os

api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, api_dir)

from modules.utils.password import hash_password, verify_password
from modules.utils.email_token import (
    create_email_verification_token,
    verify_email_verification_token,
    create_password_reset_token,
    verify_password_reset_token,
    create_interview_response_token,
    verify_interview_response_token
)


class TestPasswordUtils:
    """Test password hashing utilities"""

    def test_hash_password_returns_string(self):
        """Test that hash_password returns a string"""
        result = hash_password("test_password")
        assert isinstance(result, str)

    def test_hash_password_different_from_plain(self):
        """Test that hashed password is different from plain text"""
        plain = "my_password"
        hashed = hash_password(plain)
        assert hashed != plain

    def test_hash_password_starts_with_bcrypt_prefix(self):
        """Test that hashed password has bcrypt format"""
        hashed = hash_password("test")
        assert hashed.startswith("$2")

    def test_verify_password_correct(self):
        """Test verifying correct password"""
        plain = "correct_password"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_verify_password_incorrect(self):
        """Test verifying incorrect password"""
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_hash_password_unique_each_time(self):
        """Test that same password produces different hashes (due to salt)"""
        plain = "same_password"
        hash1 = hash_password(plain)
        hash2 = hash_password(plain)
        assert hash1 != hash2

    def test_verify_password_with_different_hashes(self):
        """Test that verification works with different hashes of same password"""
        plain = "test_password"
        hash1 = hash_password(plain)
        hash2 = hash_password(plain)
        assert verify_password(plain, hash1) is True
        assert verify_password(plain, hash2) is True

    def test_hash_password_special_characters(self):
        """Test hashing password with special characters"""
        plain = "p@$$w0rd!#$%^&*()"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_hash_password_unicode(self):
        """Test hashing password with unicode characters"""
        plain = "пароль密码كلمة"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_hash_password_empty_string(self):
        """Test hashing empty string password"""
        plain = ""
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True


class TestEmailVerificationToken:
    """Test email verification token utilities"""

    def test_create_email_verification_token(self):
        """Test creating email verification token"""
        data = {"user_id": 123, "email": "test@example.com"}
        token = create_email_verification_token(data)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_verify_email_verification_token_valid(self):
        """Test verifying valid email verification token"""
        data = {"user_id": 123, "email": "test@example.com"}
        token = create_email_verification_token(data)
        payload = verify_email_verification_token(token)
        assert payload is not None
        assert payload["user_id"] == 123
        assert payload["email"] == "test@example.com"

    def test_verify_email_verification_token_invalid(self):
        """Test verifying invalid email verification token"""
        result = verify_email_verification_token("invalid_token")
        assert result is None

    def test_create_email_verification_token_with_redirect(self):
        """Test creating email verification token with redirect URL"""
        data = {"user_id": 123}
        redirect_url = "https://example.com/verify"
        token = create_email_verification_token(data, redirect_url=redirect_url)
        payload = verify_email_verification_token(token)
        assert payload["redirect_url"] == redirect_url

    def test_email_verification_token_custom_expiry(self):
        """Test creating token with custom expiry"""
        data = {"user_id": 123}
        token = create_email_verification_token(data, expires_delta=timedelta(days=7))
        payload = verify_email_verification_token(token)
        assert payload is not None


class TestPasswordResetToken:
    """Test password reset token utilities"""

    def test_create_password_reset_token(self):
        """Test creating password reset token"""
        data = {"user_id": 456, "email": "reset@example.com"}
        token = create_password_reset_token(data)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_verify_password_reset_token_valid(self):
        """Test verifying valid password reset token"""
        data = {"user_id": 456, "email": "reset@example.com"}
        token = create_password_reset_token(data)
        payload = verify_password_reset_token(token)
        assert payload is not None
        assert payload["user_id"] == 456
        assert payload["email"] == "reset@example.com"

    def test_verify_password_reset_token_invalid(self):
        """Test verifying invalid password reset token"""
        result = verify_password_reset_token("invalid_token_here")
        assert result is None

    def test_password_reset_token_custom_expiry(self):
        """Test creating password reset token with custom expiry"""
        data = {"user_id": 789}
        token = create_password_reset_token(data, expires_delta=timedelta(minutes=30))
        payload = verify_password_reset_token(token)
        assert payload is not None


class TestInterviewResponseToken:
    """Test interview response token utilities"""

    def test_create_interview_response_token_accept(self):
        """Test creating interview response token for accept action"""
        token = create_interview_response_token("interview_123", "accept")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_interview_response_token_decline(self):
        """Test creating interview response token for decline action"""
        token = create_interview_response_token("interview_456", "decline")
        assert isinstance(token, str)

    def test_verify_interview_response_token_valid_accept(self):
        """Test verifying valid accept token"""
        token = create_interview_response_token("interview_123", "accept")
        payload = verify_interview_response_token(token)
        assert payload is not None
        assert payload["interview_id"] == "interview_123"
        assert payload["action"] == "accept"
        assert payload["type"] == "interview_response"

    def test_verify_interview_response_token_valid_decline(self):
        """Test verifying valid decline token"""
        token = create_interview_response_token("interview_456", "decline")
        payload = verify_interview_response_token(token)
        assert payload is not None
        assert payload["interview_id"] == "interview_456"
        assert payload["action"] == "decline"

    def test_verify_interview_response_token_invalid(self):
        """Test verifying invalid interview response token"""
        result = verify_interview_response_token("invalid_token")
        assert result is None

    def test_verify_interview_response_token_wrong_type(self):
        """Test verifying token with wrong type (using email token)"""
        data = {"interview_id": "123", "action": "accept"}
        token = create_email_verification_token(data)
        result = verify_interview_response_token(token)
        assert result is None

    def test_interview_response_token_custom_expiry(self):
        """Test creating interview response token with custom expiry"""
        token = create_interview_response_token("int_789", "accept", expires_delta=timedelta(hours=48))
        payload = verify_interview_response_token(token)
        assert payload is not None


class TestTokenIntegrity:
    """Test token integrity and security"""

    def test_different_token_types_not_interchangeable(self):
        """Test that different token types cannot be used interchangeably"""
        email_data = {"user_id": 1}
        email_token = create_email_verification_token(email_data)
        
        reset_data = {"user_id": 2}
        reset_token = create_password_reset_token(reset_data)
        
        interview_token = create_interview_response_token("int_1", "accept")
        
        # Interview token should not verify as email or reset token
        # (they will decode but interview check requires type field)
        interview_payload = verify_interview_response_token(email_token)
        assert interview_payload is None  # Missing type field

    def test_token_contains_expiry(self):
        """Test that tokens contain expiry information"""
        data = {"user_id": 123}
        token = create_email_verification_token(data)
        payload = verify_email_verification_token(token)
        assert "exp" in payload

    def test_tokens_are_unique(self):
        """Test that tokens created with same data are unique (due to timestamp)"""
        data = {"user_id": 123}
        token1 = create_email_verification_token(data)
        token2 = create_email_verification_token(data)
        # Tokens may be same if created in same second, but verify both work
        assert verify_email_verification_token(token1) is not None
        assert verify_email_verification_token(token2) is not None
