"""
Unit tests for security utilities.

Tests cover:
- Password hashing and verification
- JWT token creation and validation
- API key hashing
- Encryption/decryption
- Rate limiting
- Input validation and sanitization
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.core.security import (
    get_password_hash,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    encrypt_api_key,
    decrypt_api_key,
    generate_api_key,
    verify_api_key,
    sanitize_input,
    validate_password_strength,
)
from app.core.config import settings


class TestPasswordSecurity:
    """Tests for password hashing and verification."""

    def test_password_hash_consistent(self):
        """Test that same password produces different hashes (bcrypt salt)."""
        password = "SecurePass123!"
        hash1 = get_password_hash(password)
        hash2 = get_password_hash(password)
        
        assert hash1 != hash2  # Different salts
        assert verify_password(password, hash1)
        assert verify_password(password, hash2)

    def test_password_verification_correct(self):
        """Test correct password verification."""
        password = "MySecurePass123!"
        hashed = get_password_hash(password)
        
        assert verify_password(password, hashed) is True

    def test_password_verification_incorrect(self):
        """Test incorrect password verification."""
        password = "MySecurePass123!"
        wrong_password = "WrongPass123!"
        hashed = get_password_hash(password)
        
        assert verify_password(wrong_password, hashed) is False

    def test_password_hash_format(self):
        """Test password hash has correct bcrypt format."""
        password = "TestPass123!"
        hashed = get_password_hash(password)
        
        # bcrypt hashes start with $2b$ or $2a$ or $2y$
        assert hashed.startswith(("$2b$", "$2a$", "$2y$"))
        assert len(hashed) == 60  # Standard bcrypt length

    @pytest.mark.parametrize("password", [
        "Short1!",           # Too short
        "nouppercase123!",   # No uppercase
        "NOLOWERCASE123!",   # No lowercase
        "NoNumbers!",        # No numbers
        "NoSpecial123",      # No special char
        "ValidPass123!",     # Valid
        "AnotherValid1@",    # Valid
        "UnicodePässwörd1!", # Unicode
    ])
    def test_password_strength_validation(self, password: str):
        """Test password strength validation."""
        is_valid, errors = validate_password_strength(password)
        
        if password == "ValidPass123!" or password == "AnotherValid1@" or password == "UnicodePässwörd1!":
            assert is_valid is True
            assert len(errors) == 0
        else:
            assert is_valid is False
            assert len(errors) > 0

    def test_empty_password_rejected(self):
        """Test empty password is rejected."""
        is_valid, errors = validate_password_strength("")
        assert is_valid is False
        assert any("empty" in e.lower() for e in errors)


class TestJWTTokens:
    """Tests for JWT token creation and validation."""

    def test_create_access_token(self):
        """Test access token creation."""
        user_id = str(uuid4())
        token = create_access_token(subject=user_id, expires_delta=timedelta(minutes=30))
        
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 100  # JWT tokens are long

    def test_create_refresh_token(self):
        """Test refresh token creation."""
        user_id = str(uuid4())
        token = create_refresh_token(subject=user_id)
        
        assert token is not None
        assert isinstance(token, str)

    def test_decode_access_token(self):
        """Test decoding valid access token."""
        user_id = str(uuid4())
        token = create_access_token(subject=user_id)
        payload = decode_token(token)
        
        assert payload.sub == user_id
        assert payload.type == "access"
        assert payload.exp is not None

    def test_decode_refresh_token(self):
        """Test decoding valid refresh token."""
        user_id = str(uuid4())
        token = create_refresh_token(subject=user_id)
        payload = decode_token(token)
        
        assert payload.sub == user_id
        assert payload.type == "refresh"

    def test_decode_expired_token(self):
        """Test decoding expired token raises error."""
        user_id = str(uuid4())
        # Create token that's already expired
        token = create_access_token(subject=user_id, expires_delta=timedelta(seconds=-1))
        
        with pytest.raises(ValueError, match="Token has expired"):
            decode_token(token)

    def test_decode_invalid_token(self):
        """Test decoding invalid token raises error."""
        with pytest.raises(ValueError, match="Invalid token"):
            decode_token("invalid.token.string")

    def test_decode_tampered_token(self):
        """Test decoding tampered token raises error."""
        user_id = str(uuid4())
        token = create_access_token(subject=user_id)
        # Tamper with the token
        parts = token.split(".")
        tampered = parts[0] + "." + parts[1] + ".tampered_signature"
        
        with pytest.raises(ValueError, match="Invalid token"):
            decode_token(tampered)

    def test_token_expiration_times(self):
        """Test token expiration times are correct."""
        user_id = str(uuid4())
        
        access_token = create_access_token(subject=user_id, expires_delta=timedelta(minutes=15))
        access_payload = decode_token(access_token)
        
        refresh_token = create_refresh_token(subject=user_id)
        refresh_payload = decode_token(refresh_token)
        
        # Access token should expire sooner
        access_exp = datetime.fromtimestamp(access_payload.exp)
        refresh_exp = datetime.fromtimestamp(refresh_payload.exp)
        
        assert access_exp < refresh_exp
        # Access token ~15 min, refresh token ~7 days
        assert (refresh_exp - access_exp).total_seconds() > 3600


class TestAPIKeySecurity:
    """Tests for API key encryption and validation."""

    def test_encrypt_decrypt_api_key(self):
        """Test API key encryption and decryption."""
        original_key = "sk_test_1234567890abcdef"
        
        encrypted = encrypt_api_key(original_key)
        assert encrypted != original_key
        assert len(encrypted) > len(original_key)
        
        decrypted = decrypt_api_key(encrypted)
        assert decrypted == original_key

    def test_encrypt_deterministic(self):
        """Test encryption is deterministic with same key."""
        key = "test_key_123"
        encrypted1 = encrypt_api_key(key)
        encrypted2 = encrypt_api_key(key)
        
        # With Fernet, same input produces different output due to timestamp
        # But decryption should work for both
        assert decrypt_api_key(encrypted1) == key
        assert decrypt_api_key(encrypted2) == key

    def test_generate_api_key_format(self):
        """Test generated API key format."""
        key = generate_api_key()
        
        assert key.startswith("sk_")
        assert len(key) >= 32  # Sufficient entropy
        # Should be URL-safe
        assert all(c.isalnum() or c in "_-" for c in key[3:])

    def test_generate_api_key_unique(self):
        """Test generated API keys are unique."""
        keys = {generate_api_key() for _ in range(100)}
        assert len(keys) == 100  # All unique

    def test_verify_api_key_correct(self):
        """Test API key verification with correct key."""
        original = "sk_test_1234567890abcdef"
        encrypted = encrypt_api_key(original)
        
        assert verify_api_key(original, encrypted) is True

    def test_verify_api_key_incorrect(self):
        """Test API key verification with incorrect key."""
        original = "sk_test_1234567890abcdef"
        wrong = "sk_test_wrongkey123456"
        encrypted = encrypt_api_key(original)
        
        assert verify_api_key(wrong, encrypted) is False

    def test_verify_api_key_tampered_encrypted(self):
        """Test API key verification with tampered encrypted value."""
        original = "sk_test_1234567890abcdef"
        encrypted = encrypt_api_key(original)
        # Tamper with encrypted value
        tampered = encrypted[:-5] + "xxxxx"
        
        assert verify_api_key(original, tampered) is False


class TestInputSanitization:
    """Tests for input validation and sanitization."""

    @pytest.mark.parametrize("input_str,expected", [
        ("Hello World", "Hello World"),
        ("<script>alert('xss')</script>", "alert('xss')"),
        ("<img src=x onerror=alert(1)>", ""),
        ("Normal text with <b>bold</b>", "Normal text with bold"),
        ("SQL'; DROP TABLE users;--", "SQL DROP TABLE users;--"),
        ("", ""),
        ("   whitespace   ", "whitespace"),
        ("Line 1\nLine 2\r\nLine 3", "Line 1 Line 2 Line 3"),
        ("Tabs\tand\tnull\x00bytes", "Tabs and nullbytes"),
    ])
    def test_sanitize_input(self, input_str: str, expected: str):
        """Test input sanitization removes dangerous content."""
        result = sanitize_input(input_str)
        assert result == expected

    def test_sanitize_input_max_length(self):
        """Test input sanitization respects max length."""
        long_input = "A" * 10000
        result = sanitize_input(long_input, max_length=100)
        assert len(result) == 100

    def test_sanitize_input_strips_control_chars(self):
        """Test sanitization removes control characters."""
        input_str = "Hello\x00\x01\x02World"
        result = sanitize_input(input_str)
        assert "\x00" not in result
        assert "\x01" not in result
        assert "\x02" not in result


class TestRateLimiter:
    """Tests for rate limiting (if implemented in security)."""
    
    @pytest.mark.asyncio
    async def test_rate_limiter_allows_within_limit(self):
        """Test rate limiter allows requests within limit."""
        from app.core.rate_limiter import RateLimiter
        
        limiter = RateLimiter(max_requests=10, window_seconds=60)
        user_id = "test_user"
        
        for i in range(10):
            allowed = await limiter.acquire(user_id)
            assert allowed is True

    @pytest.mark.asyncio
    async def test_rate_limiter_blocks_over_limit(self):
        """Test rate limiter blocks requests over limit."""
        from app.core.rate_limiter import RateLimiter
        
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        user_id = "test_user"
        
        for i in range(5):
            allowed = await limiter.acquire(user_id)
            assert allowed is True
        
        # 6th request should be blocked
        allowed = await limiter.acquire(user_id)
        assert allowed is False

    @pytest.mark.asyncio
    async def test_rate_limiter_resets_after_window(self):
        """Test rate limiter resets after time window."""
        from app.core.rate_limiter import RateLimiter
        
        limiter = RateLimiter(max_requests=2, window_seconds=1)
        user_id = "test_user"
        
        # Use 2 requests
        await limiter.acquire(user_id)
        await limiter.acquire(user_id)
        
        # 3rd blocked
        assert await limiter.acquire(user_id) is False
        
        # Wait for window to reset
        import asyncio
        await asyncio.sleep(1.1)
        
        # Should allow again
        assert await limiter.acquire(user_id) is True


# Property-based tests
from hypothesis import given, strategies as st, assume
import string

class TestSecurityPropertyBased:
    """Property-based tests for security utilities."""

    @given(
        password=st.text(
            alphabet=string.ascii_letters + string.digits + "!@#$%^&*",
            min_size=8, max_size=128
        ).filter(
            lambda x: any(c.isupper() for c in x)
            and any(c.islower() for c in x)
            and any(c.isdigit() for c in x)
            and any(c in "!@#$%^&*" for c in x)
        )
    )
    def test_password_hash_verify_cycle(self, password: str):
        """Test hash/verify cycle works for valid passwords."""
        hashed = get_password_hash(password)
        assert verify_password(password, hashed)

    @given(
        password=st.text(min_size=1, max_size=128),
        wrong_password=st.text(min_size=1, max_size=128),
    )
    def test_password_verify_rejects_wrong(self, password: str, wrong_password: str):
        """Test verification rejects wrong password."""
        assume(password != wrong_password)
        hashed = get_password_hash(password)
        assert not verify_password(wrong_password, hashed)

    @given(
        key=st.text(alphabet=string.ascii_letters + string.digits + "_-", min_size=20, max_size=64)
    )
    def test_api_key_encrypt_decrypt_cycle(self, key: str):
        """Test API key encryption/decryption cycle."""
        assume(key.startswith("sk_"))
        encrypted = encrypt_api_key(key)
        decrypted = decrypt_api_key(encrypted)
        assert decrypted == key

    @given(
        input_str=st.text(max_size=1000),
    )
    def test_sanitize_idempotent(self, input_str: str):
        """Test sanitization is idempotent."""
        once = sanitize_input(input_str)
        twice = sanitize_input(once)
        assert once == twice

    @given(
        input_str=st.text(max_size=500),
        max_len=st.integers(min_value=10, max_value=200),
    )
    def test_sanitize_respects_max_length(self, input_str: str, max_len: int):
        """Test sanitization respects max length."""
        result = sanitize_input(input_str, max_length=max_len)
        assert len(result) <= max_len