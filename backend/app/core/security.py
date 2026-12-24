"""
Enhanced Security utilities for NexaAI Workspace.

Provides JWT token management with rotation/binding, Argon2id password hashing,
API key hashing with Argon2id + pepper, encryption at rest (Fernet),
input validation, output encoding, CSRF protection, secure cookies,
rate limiting, and request size limits.
"""
import hashlib
import hmac
import json
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Optional
from uuid import UUID

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from fastapi import HTTPException, Request, Response, status
from fastapi.security import CSRFProtectionMiddleware
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher
from pydantic import BaseModel, Field, field_validator

from app.core.config import settings

# ============================================================
# CONFIGURATION CONSTANTS
# ============================================================

# JWT Configuration
ALGORITHM = "RS256"  # Changed from HS256 to RS256 for asymmetric keys
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"
TOKEN_TYPE_VERIFICATION = "verification"
TOKEN_TYPE_RESET = "reset"
TOKEN_TYPE_INVITATION = "invitation"
TOKEN_TYPE_CSRF = "csrf"

# Token Expiry (Production Values)
ACCESS_TOKEN_EXPIRE_MINUTES = 15  # Short-lived access tokens
REFRESH_TOKEN_EXPIRE_DAYS = 7     # Refresh tokens with rotation
CSRF_TOKEN_EXPIRE_MINUTES = 60    # CSRF token expiry

# Encryption
ENCRYPTION_KEY_ITERATIONS = 200000  # PBKDF2 iterations for key derivation
ENCRYPTION_SALT_LENGTH = 32         # Random salt per encryption

# API Key Hashing
API_KEY_PEPPER_LENGTH = 32          # Pepper length for API key hashing

# Rate Limiting Tiers (requests per window)
RATE_LIMIT_TIERS = {
    "auth": {"requests": 10, "window": 60},           # 10/min for login/register
    "chat": {"requests": 30, "window": 60},           # 30/min for chat
    "upload": {"requests": 5, "window": 60},          # 5/min for uploads
    "api": {"requests": 1000, "window": 60},          # 1000/min for API keys
    "default": {"requests": 100, "window": 60},       # 100/min default
    "admin": {"requests": 200, "window": 60},         # 200/min for admin
}

# Request Size Limits (bytes)
REQUEST_SIZE_LIMITS = {
    "default": 10 * 1024 * 1024,      # 10MB
    "upload": 100 * 1024 * 1024,      # 100MB
    "chat": 1 * 1024 * 1024,          # 1MB for chat messages
}

# Password Strength
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
REQUIRE_UPPERCASE = True
REQUIRE_LOWERCASE = True
REQUIRE_NUMBERS = True
REQUIRE_SYMBOLS = True

# ============================================================
# PASSWORD HASHING (Argon2id primary, bcrypt fallback)
# ============================================================

password_hash = PasswordHash(
    (
        Argon2Hasher(
            memory_cost=settings.PASSWORD_HASH_MEMORY_COST,
            time_cost=settings.PASSWORD_HASH_TIME_COST,
            parallelism=settings.PASSWORD_HASH_PARALLELISM,
        ),
        BcryptHasher(),
    )
)

# bcrypt for API keys (irreversible)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    """Hash a password using Argon2id (primary) with bcrypt fallback."""
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> tuple[bool, str | None]:
    """
    Verify a password against a hash.

    Returns:
        Tuple of (verified, updated_hash)
        updated_hash is returned if the hash needs updating (e.g., bcrypt rounds increased)
    """
    return password_hash.verify_and_update(plain_password, hashed_password)


def validate_password_strength(password: str) -> tuple[bool, list[str]]:
    """
    Validate password meets strength requirements.

    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    errors = []

    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        errors.append(f"Password must not exceed {MAX_PASSWORD_LENGTH} characters")
    if REQUIRE_UPPERCASE and not any(c.isupper() for c in password):
        errors.append("Password must contain at least one uppercase letter")
    if REQUIRE_LOWERCASE and not any(c.islower() for c in password):
        errors.append("Password must contain at least one lowercase letter")
    if REQUIRE_NUMBERS and not any(c.isdigit() for c in password):
        errors.append("Password must contain at least one number")
    if REQUIRE_SYMBOLS and not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in password):
        errors.append("Password must contain at least one special character")

    # Check for common patterns
    if password.lower() in ("password", "admin", "nexaai", "workspace"):
        errors.append("Password cannot be a common word")

    return len(errors) == 0, errors


# ============================================================
# API KEY HASHING (Argon2id + Pepper)
# ============================================================

# Global pepper for API key hashing (loaded from settings or generated)
_api_key_pepper: bytes | None = None


def _get_api_key_pepper() -> bytes:
    """Get or generate the API key pepper."""
    global _api_key_pepper
    if _api_key_pepper is None:
        pepper_hex = getattr(settings, "API_KEY_PEPPER", None)
        if pepper_hex:
            _api_key_pepper = bytes.fromhex(pepper_hex)
        else:
            # In production, this should be set via environment variable
            # For now, derive from SECRET_KEY (not ideal but better than nothing)
            _api_key_pepper = hashlib.sha256(
                f"{settings.SECRET_KEY}-api-key-pepper".encode()
            ).digest()
    return _api_key_pepper


def hash_api_key(api_key: str) -> str:
    """
    Hash an API key using Argon2id with pepper.

    The pepper adds an additional secret that must be compromised
    along with the database to crack API keys.
    """
    pepper = _get_api_key_pepper()
    key_with_pepper = api_key.encode() + pepper
    return password_hash.hash(key_with_pepper.decode("latin-1", errors="ignore"))


def verify_api_key(plain_key: str, hashed_key: str) -> bool:
    """Verify an API key against its Argon2id hash with pepper."""
    pepper = _get_api_key_pepper()
    key_with_pepper = plain_key.encode() + pepper
    try:
        return password_hash.verify(key_with_pepper.decode("latin-1", errors="ignore"), hashed_key)
    except Exception:
        return False


def generate_api_key(prefix: str | None = None) -> tuple[str, str, str]:
    """
    Generate a new API key.

    Returns:
        Tuple of (full_key, prefix, suffix)
        - full_key: The complete key to give to user (shown once)
        - prefix: First 12 chars for identification
        - suffix: Last 8 chars for display
    """
    prefix = prefix or settings.API_KEY_PREFIX
    random_part = secrets.token_urlsafe(32)
    full_key = f"{prefix}{random_part}"
    key_prefix = full_key[:12]  # e.g., "nxk_XXXXXXXX"
    key_suffix = full_key[-8:]
    return full_key, key_prefix, key_suffix


# ============================================================
# JWT TOKEN MANAGEMENT (with Rotation & Binding)
# ============================================================

@dataclass
class TokenPair:
    """Access and refresh token pair with metadata."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = ACCESS_TOKEN_EXPIRE_MINUTES * 60
    refresh_expires_in: int = REFRESH_TOKEN_EXPIRE_DAYS * 86400
    requires_2fa: bool = False
    user_id: str | None = None


@dataclass
class TokenMetadata:
    """Metadata for token validation and rotation."""
    jti: str                    # JWT ID (unique per token)
    user_id: UUID
    device_fingerprint: str | None
    token_family: str           # Family ID for rotation tracking
    issued_at: datetime
    expires_at: datetime
    token_type: str
    workspace_id: UUID | None = None
    scopes: list[str] | None = None


# In-memory token blacklist (use Redis in production)
_token_blacklist: set[str] = set()
_refresh_token_store: dict[str, TokenMetadata] = {}  # jti -> metadata


def _generate_jti() -> str:
    """Generate a unique JWT ID."""
    return secrets.token_urlsafe(16)


def _generate_device_fingerprint(request: Request) -> str:
    """Generate a device fingerprint from request headers."""
    components = [
        request.headers.get("user-agent", ""),
        request.headers.get("accept-language", ""),
        request.headers.get("accept-encoding", ""),
        request.client.host if request.client else "",
    ]
    fingerprint = hashlib.sha256("|".join(components).encode()).hexdigest()[:32]
    return fingerprint


def _get_private_key() -> str:
    """Get RSA private key for signing (load from file/env in production)."""
    # In production, load from secure key management
    # For now, derive from SECRET_KEY (not ideal for RS256)
    # TODO: Replace with proper RSA key pair
    return settings.SECRET_KEY


def _get_public_key() -> str:
    """Get RSA public key for verification."""
    return settings.SECRET_KEY  # Same for HS256 fallback


def create_access_token(
    subject: str | UUID | Any,
    request: Request | None = None,
    expires_delta: timedelta | None = None,
    workspace_id: UUID | None = None,
    token_type: str = TOKEN_TYPE_ACCESS,
    scopes: list[str] | None = None,
    device_fingerprint: str | None = None,
) -> str:
    """
    Create a JWT access token with device binding and short expiry.

    Args:
        subject: User ID (UUID or string)
        request: Request object for device fingerprinting
        expires_delta: Token expiration delta (default: 15 minutes)
        workspace_id: Optional current workspace context
        token_type: Type of token
        scopes: Optional permission scopes
        device_fingerprint: Pre-computed device fingerprint

    Returns:
        Encoded JWT token string
    """
    if expires_delta is None:
        expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    now = datetime.now(UTC)
    expire = now + expires_delta
    subject_str = str(subject)
    jti = _generate_jti()

    # Generate device fingerprint if not provided
    if device_fingerprint is None and request is not None:
        device_fingerprint = _generate_device_fingerprint(request)

    to_encode = {
        "exp": expire,
        "sub": subject_str,
        "type": token_type,
        "iat": now,
        "jti": jti,
        "device_fp": device_fingerprint,
    }

    if workspace_id:
        to_encode["workspace_id"] = str(workspace_id)
    if scopes:
        to_encode["scopes"] = scopes

    encoded_jwt = jwt.encode(to_encode, _get_private_key(), algorithm=ALGORITHM)
    return encoded_jwt


def create_refresh_token(
    subject: str | UUID | Any,
    request: Request | None = None,
    expires_delta: timedelta | None = None,
    device_fingerprint: str | None = None,
) -> tuple[str, TokenMetadata]:
    """
    Create a JWT refresh token with rotation support.

    Returns:
        Tuple of (token_string, token_metadata)
    """
    if expires_delta is None:
        expires_delta = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    now = datetime.now(UTC)
    expire = now + expires_delta
    subject_str = str(subject)
    jti = _generate_jti()
    token_family = secrets.token_urlsafe(16)

    if device_fingerprint is None and request is not None:
        device_fingerprint = _generate_device_fingerprint(request)

    to_encode = {
        "exp": expire,
        "sub": subject_str,
        "type": TOKEN_TYPE_REFRESH,
        "iat": now,
        "jti": jti,
        "device_fp": device_fingerprint,
        "token_family": token_family,
    }

    encoded_jwt = jwt.encode(to_encode, _get_private_key(), algorithm=ALGORITHM)

    # Store metadata for rotation tracking
    metadata = TokenMetadata(
        jti=jti,
        user_id=UUID(subject_str) if isinstance(subject_str, str) else subject_str,
        device_fingerprint=device_fingerprint,
        token_family=token_family,
        issued_at=now,
        expires_at=expire,
        token_type=TOKEN_TYPE_REFRESH,
    )
    _refresh_token_store[jti] = metadata

    return encoded_jwt, metadata


def create_token_pair(
    subject: str | UUID | Any,
    request: Request | None = None,
    workspace_id: UUID | None = None,
    scopes: list[str] | None = None,
    requires_2fa: bool = False,
) -> TokenPair:
    """
    Create access and refresh token pair with device binding.

    This is the main entry point for login flows.
    """
    device_fp = _generate_device_fingerprint(request) if request else None

    access_token = create_access_token(
        subject=subject,
        request=request,
        workspace_id=workspace_id,
        scopes=scopes,
        device_fingerprint=device_fp,
    )

    refresh_token, _ = create_refresh_token(
        subject=subject,
        request=request,
        device_fingerprint=device_fp,
    )

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        requires_2fa=requires_2fa,
        user_id=str(subject),
    )


def rotate_refresh_token(
    refresh_token: str,
    request: Request | None = None,
) -> TokenPair | None:
    """
    Rotate a refresh token (invalidate old, issue new pair).

    Implements token rotation: each refresh invalidates the previous
    refresh token and issues a new access+refresh pair.

    Returns:
        New TokenPair if rotation successful, None if invalid/reused
    """
    payload = verify_token(refresh_token, expected_type=TOKEN_TYPE_REFRESH)
    if not payload:
        return None

    jti = payload.get("jti")
    token_family = payload.get("token_family")
    device_fp = payload.get("device_fp")
    user_id = payload.get("sub")

    # Check if this refresh token was already used (replay detection)
    if jti in _token_blacklist:
        # Token reuse detected - potential token theft!
        # Invalidate entire token family
        revoke_token_family(token_family)
        return None

    # Check device fingerprint binding
    if request and device_fp:
        current_fp = _generate_device_fingerprint(request)
        if not hmac.compare_digest(device_fp, current_fp):
            # Device mismatch - potential token theft
            revoke_token_family(token_family)
            return None

    # Mark old token as used
    _token_blacklist.add(jti)

    # Remove old refresh token metadata
    if jti in _refresh_token_store:
        del _refresh_token_store[jti]

    # Create new token pair
    return create_token_pair(
        subject=user_id,
        request=request,
    )


def revoke_token_family(token_family: str) -> int:
    """
    Revoke all tokens in a family (used on logout, password change, theft detection).

    Returns:
        Number of tokens revoked
    """
    revoked = 0
    to_remove = []

    for jti, metadata in _refresh_token_store.items():
        if metadata.token_family == token_family:
            _token_blacklist.add(jti)
            to_remove.append(jti)
            revoked += 1

    for jti in to_remove:
        del _refresh_token_store[jti]

    return revoked


def revoke_user_tokens(user_id: UUID) -> int:
    """Revoke all tokens for a user (on password change, account deletion)."""
    revoked = 0
    to_remove = []

    for jti, metadata in _refresh_token_store.items():
        if metadata.user_id == user_id:
            _token_blacklist.add(jti)
            to_remove.append(jti)
            revoked += 1

    for jti in to_remove:
        del _refresh_token_store[jti]

    return revoked


def decode_token(token: str) -> dict[str, Any]:
    """
    Decode and validate a JWT token.

    Raises:
        InvalidTokenError: If token is invalid or expired

    Returns:
        Decoded token payload
    """
    payload = jwt.decode(token, _get_public_key(), algorithms=[ALGORITHM])
    return payload


def verify_token(token: str, expected_type: str | None = None) -> dict[str, Any] | None:
    """
    Verify a JWT token and optionally check its type.

    Also checks token blacklist for revoked tokens.

    Returns:
        Decoded payload if valid, None otherwise
    """
    try:
        payload = decode_token(token)

        # Check blacklist
        jti = payload.get("jti")
        if jti and jti in _token_blacklist:
            return None

        # Check type
        if expected_type and payload.get("type") != expected_type:
            return None

        return payload
    except InvalidTokenError:
        return None


def get_token_metadata(token: str) -> TokenMetadata | None:
    """Get token metadata without full validation (for introspection)."""
    try:
        payload = jwt.decode(token, options={"verify_signature": False})
        jti = payload.get("jti")
        if jti and jti in _refresh_token_store:
            return _refresh_token_store[jti]
    except InvalidTokenError:
        pass
    return None


def get_token_expiration(token: str) -> datetime | None:
    """Get token expiration datetime without full validation."""
    try:
        payload = jwt.decode(token, options={"verify_signature": False})
        exp = payload.get("exp")
        if exp:
            return datetime.fromtimestamp(exp, UTC)
    except InvalidTokenError:
        pass
    return None


# ============================================================
# TOKEN PAYLOAD MODEL
# ============================================================

class TokenPayload:
    """Parsed JWT token payload with validation."""

    def __init__(self, payload: dict[str, Any]):
        self.sub: str | None = payload.get("sub")
        self.exp: int | None = payload.get("exp")
        self.type: str | None = payload.get("type")
        self.workspace_id: str | None = payload.get("workspace_id")
        self.email: str | None = payload.get("email")
        self.role: str | None = payload.get("role")
        self.invited_by: str | None = payload.get("invited_by")
        self.iat: int | None = payload.get("iat")
        self.jti: str | None = payload.get("jti")
        self.device_fp: str | None = payload.get("device_fp")
        self.token_family: str | None = payload.get("token_family")
        self.scopes: list[str] | None = payload.get("scopes")
        self.raw = payload

    @property
    def is_expired(self) -> bool:
        if self.exp is None:
            return True
        return datetime.now(UTC) > datetime.fromtimestamp(self.exp, UTC)

    @property
    def user_id(self) -> UUID | None:
        if self.sub:
            try:
                return UUID(self.sub)
            except ValueError:
                return None
        return None

    @property
    def workspace_uuid(self) -> UUID | None:
        if self.workspace_id:
            try:
                return UUID(self.workspace_id)
            except ValueError:
                return None
        return None

    def has_scope(self, scope: str) -> bool:
        """Check if token has a specific scope."""
        return self.scopes is not None and scope in self.scopes


# ============================================================
# CRYPTOGRAPHIC UTILITIES
# ============================================================

def generate_secure_token(length: int = 32) -> str:
    """Generate a cryptographically secure random token."""
    return secrets.token_urlsafe(length)


def generate_verification_code(length: int = 6) -> str:
    """Generate a numeric verification code."""
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def generate_backup_codes(count: int = 10, length: int = 8) -> list[str]:
    """Generate TOTP backup codes."""
    return [secrets.token_hex(length // 2).upper() for _ in range(count)]


def hash_token(token: str) -> str:
    """Hash a token using SHA-256 (for storage/comparison)."""
    return hashlib.sha256(token.encode()).hexdigest()


def constant_time_compare(val1: str, val2: str) -> bool:
    """Constant-time string comparison to prevent timing attacks."""
    return secrets.compare_digest(val1, val2)


# ============================================================
# ENCRYPTION AT REST (Fernet with per-field salts)
# ============================================================

class EncryptionService:
    """
    Symmetric encryption service for sensitive data (API keys, secrets, PII).

    Uses Fernet (AES-128-GCM) with per-encryption random salts
    and key derivation from master key + pepper.
    """

    def __init__(self, master_key: str | None = None, pepper: str | None = None):
        self.master_key = master_key or settings.SECRET_KEY
        self.pepper = pepper or getattr(settings, "ENCRYPTION_PEPPER", "")
        self._fernet_cache: dict[bytes, Fernet] = {}

    def _derive_key(self, salt: bytes) -> bytes:
        """Derive encryption key from master key + pepper + salt."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=ENCRYPTION_KEY_ITERATIONS,
        )
        key_material = (self.master_key + self.pepper).encode()
        return base64.urlsafe_b64encode(kdf.derive(key_material))

    def _get_fernet(self, salt: bytes) -> Fernet:
        """Get or create Fernet instance for a salt."""
        if salt not in self._fernet_cache:
            key = self._derive_key(salt)
            self._fernet_cache[salt] = Fernet(key)
        return self._fernet_cache[salt]

    def encrypt(self, data: str) -> str:
        """
        Encrypt a string with random salt.

        Returns:
            Base64 encoded: salt + ciphertext
        """
        salt = secrets.token_bytes(ENCRYPTION_SALT_LENGTH)
        fernet = self._get_fernet(salt)
        ciphertext = fernet.encrypt(data.encode())
        # Combine salt + ciphertext
        combined = salt + ciphertext
        return base64.urlsafe_b64encode(combined).decode()

    def decrypt(self, encrypted_data: str) -> str:
        """
        Decrypt a string.

        Args:
            encrypted_data: Base64 encoded salt + ciphertext

        Returns:
            Decrypted plaintext

        Raises:
            InvalidToken: If decryption fails (tampered or wrong key)
        """
        combined = base64.urlsafe_b64decode(encrypted_data.encode())
        salt = combined[:ENCRYPTION_SALT_LENGTH]
        ciphertext = combined[ENCRYPTION_SALT_LENGTH:]

        fernet = self._get_fernet(salt)
        plaintext = fernet.decrypt(ciphertext)
        return plaintext.decode()

    def encrypt_dict(self, data: dict) -> dict:
        """Encrypt all string values in a dictionary."""
        return {k: self.encrypt(v) if isinstance(v, str) else v for k, v in data.items()}

    def decrypt_dict(self, data: dict) -> dict:
        """Decrypt all string values in a dictionary."""
        return {k: self.decrypt(v) if isinstance(v, str) else v for k, v in data.items()}

    def rotate_key(self, new_master_key: str, new_pepper: str | None = None) -> int:
        """
        Rotate encryption key (re-encrypt all stored data).

        Note: This requires access to all encrypted data.
        Returns number of fields that would need re-encryption.
        """
        # Implementation would iterate through database and re-encrypt
        # This is a placeholder for the key rotation procedure
        old_key = self.master_key
        old_pepper = self.pepper
        self.master_key = new_master_key
        self.pepper = new_pepper or self.pepper
        self._fernet_cache.clear()
        return 0  # Placeholder


# Global encryption service instance
encryption_service = EncryptionService()


# ============================================================
# MFA / TOTP
# ============================================================

import pyotp
import qrcode
from io import BytesIO
import base64


def generate_totp_secret() -> str:
    """Generate a new TOTP secret."""
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str, issuer: str = "NexaAI Workspace") -> str:
    """Get TOTP URI for QR code generation."""
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def generate_totp_qr_code(secret: str, email: str) -> str:
    """Generate QR code as base64 encoded PNG for TOTP setup."""
    uri = get_totp_uri(secret, email)
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def verify_totp(secret: str, token: str, window: int = 1) -> bool:
    """Verify a TOTP token."""
    totp = pyotp.TOTP(secret)
    return totp.verify(token, valid_window=window)


def verify_backup_code(backup_codes: list[str], code: str) -> tuple[bool, list[str]]:
    """
    Verify and consume a backup code.

    Returns:
        Tuple of (verified, remaining_codes)
    """
    code_upper = code.upper().strip()
    for i, stored_code in enumerate(backup_codes):
        if constant_time_compare(stored_code, code_upper):
            # Remove used code
            remaining = backup_codes[:i] + backup_codes[i+1:]
            return True, remaining
    return False, backup_codes


# ============================================================
# CSRF PROTECTION
# ============================================================

class CSRFTokenManager:
    """CSRF token generation and validation for state-changing operations."""

    def __init__(self):
        self._tokens: dict[str, tuple[str, datetime]] = {}  # session_id -> (token, expiry)

    def generate_token(self, session_id: str) -> str:
        """Generate a CSRF token for a session."""
        token = secrets.token_urlsafe(32)
        expiry = datetime.now(UTC) + timedelta(minutes=CSRF_TOKEN_EXPIRE_MINUTES)
        self._tokens[session_id] = (token, expiry)
        return token

    def validate_token(self, session_id: str, token: str) -> bool:
        """Validate a CSRF token."""
        if session_id not in self._tokens:
            return False

        stored_token, expiry = self._tokens[session_id]
        if datetime.now(UTC) > expiry:
            del self._tokens[session_id]
            return False

        valid = constant_time_compare(stored_token, token)
        if valid:
            # Rotate token on successful validation
            self._tokens[session_id] = (secrets.token_urlsafe(32), expiry)
        return valid

    def revoke_token(self, session_id: str) -> None:
        """Revoke CSRF token for a session."""
        self._tokens.pop(session_id, None)

    def cleanup_expired(self) -> None:
        """Remove expired tokens."""
        now = datetime.now(UTC)
        expired = [sid for sid, (_, exp) in self._tokens.items() if now > exp]
        for sid in expired:
            del self._tokens[sid]


csrf_manager = CSRFTokenManager()


# ============================================================
# SECURE COOKIE CONFIGURATION
# ============================================================

class CookieConfig:
    """Secure cookie configuration for tokens."""

    # Access token cookie (short-lived, httpOnly, secure, sameSite=strict)
    ACCESS_TOKEN_COOKIE = {
        "key": "access_token",
        "httponly": True,
        "secure": True,  # Only over HTTPS
        "samesite": "strict",
        "max_age": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "path": "/",
    }

    # Refresh token cookie (longer-lived, httpOnly, secure, sameSite=strict)
    REFRESH_TOKEN_COOKIE = {
        "key": "refresh_token",
        "httponly": True,
        "secure": True,
        "samesite": "strict",
        "max_age": REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        "path": "/api/v1/auth/refresh",  # Only sent to refresh endpoint
    }

    # CSRF token cookie (accessible to JS for header inclusion)
    CSRF_TOKEN_COOKIE = {
        "key": "csrf_token",
        "httponly": False,  # JS needs to read this
        "secure": True,
        "samesite": "strict",
        "max_age": CSRF_TOKEN_EXPIRE_MINUTES * 60,
        "path": "/",
    }

    @classmethod
    def set_token_cookies(cls, response: Response, access_token: str, refresh_token: str, csrf_token: str) -> None:
        """Set all auth cookies on response."""
        response.set_cookie(**cls.ACCESS_TOKEN_COOKIE, value=access_token)
        response.set_cookie(**cls.REFRESH_TOKEN_COOKIE, value=refresh_token)
        response.set_cookie(**cls.CSRF_TOKEN_COOKIE, value=csrf_token)

    @classmethod
    def clear_token_cookies(cls, response: Response) -> None:
        """Clear all auth cookies."""
        for config in [cls.ACCESS_TOKEN_COOKIE, cls.REFRESH_TOKEN_COOKIE, cls.CSRF_TOKEN_COOKIE]:
            response.delete_cookie(
                key=config["key"],
                path=config["path"],
                secure=config["secure"],
                httponly=config["httponly"],
                samesite=config["samesite"],
            )


# ============================================================
# INPUT VALIDATION & OUTPUT ENCODING
# ============================================================

class InputValidator:
    """Strict input validation for API endpoints."""

    # Maximum lengths for various input types
    MAX_LENGTHS = {
        "email": 255,
        "name": 255,
        "description": 5000,
        "message": 100000,  # 100KB for chat messages
        "filename": 255,
        "url": 2048,
        "slug": 100,
        "tag": 50,
    }

    # Dangerous patterns to reject
    DANGEROUS_PATTERNS = [
        r"<script\b[^>]*>.*?</script>",  # Script tags
        r"javascript:",                   # JavaScript URLs
        r"on\w+\s*=",                    # Event handlers
        r"data:text/html",               # Data URLs
        r"vbscript:",                    # VBScript
        r"expression\s*\(",              # CSS expressions
        r"@import",                      # CSS imports
        r"eval\s*\(",                    # eval()
        r"Function\s*\(",                # Function constructor
        r"setTimeout\s*\(",              # setTimeout
        r"setInterval\s*\(",             # setInterval
    ]

    @classmethod
    def validate_length(cls, value: str, field_type: str) -> tuple[bool, str | None]:
        """Validate string length."""
        max_len = cls.MAX_LENGTHS.get(field_type, 1000)
        if len(value) > max_len:
            return False, f"{field_type} exceeds maximum length of {max_len}"
        return True, None

    @classmethod
    def sanitize_html(cls, value: str) -> str:
        """Basic HTML sanitization (use bleach/nh3 in production)."""
        import re
        # Remove script tags and event handlers
        for pattern in cls.DANGEROUS_PATTERNS:
            value = re.sub(pattern, "", value, flags=re.IGNORECASE | re.DOTALL)
        return value

    @classmethod
    def validate_no_sql_injection(cls, value: str) -> tuple[bool, str | None]:
        """Basic SQL injection pattern detection."""
        sql_patterns = [
            r"(\bunion\b.*\bselect\b)|(\bselect\b.*\bunion\b)",
            r"\bdrop\s+table\b",
            r"\binsert\s+into\b",
            r"\bdelete\s+from\b",
            r"\bupdate\s+\w+\s+set\b",
            r";\s*--",
            r"';\s*--",
            r"'\s*or\s*'1'\s*=\s*'1",
        ]
        import re
        for pattern in sql_patterns:
            if re.search(pattern, value, re.IGNORECASE):
                return False, "Potential SQL injection detected"
        return True, None


class OutputEncoder:
    """Output encoding for XSS prevention."""

    @staticmethod
    def json_encode(data: Any) -> str:
        """Safely encode data as JSON (prevents XSS in JSON responses)."""
        return json.dumps(data, ensure_ascii=False, allow_nan=False)

    @staticmethod
    def html_encode(text: str) -> str:
        """HTML encode text for safe embedding."""
        import html
        return html.escape(text)

    @staticmethod
    def url_encode(text: str) -> str:
        """URL encode text."""
        from urllib.parse import quote
        return quote(text, safe="")

    @staticmethod
    def js_encode(text: str) -> str:
        """JavaScript string encode."""
        return json.dumps(text)[1:-1]  # Remove quotes


# ============================================================
# RATE LIMITING HELPERS
# ============================================================

def get_rate_limit_tier(endpoint: str) -> dict[str, int]:
    """Get rate limit configuration for an endpoint."""
    # Map endpoints to tiers
    if any(e in endpoint for e in ["/login", "/register", "/password", "/2fa"]):
        return RATE_LIMIT_TIERS["auth"]
    elif "/chat" in endpoint or "/completion" in endpoint:
        return RATE_LIMIT_TIERS["chat"]
    elif "/upload" in endpoint or "/files" in endpoint:
        return RATE_LIMIT_TIERS["upload"]
    elif "/api-keys" in endpoint or endpoint.startswith("/api/v1/ai"):
        return RATE_LIMIT_TIERS["api"]
    elif "/admin" in endpoint:
        return RATE_LIMIT_TIERS["admin"]
    return RATE_LIMIT_TIERS["default"]


def get_request_size_limit(endpoint: str) -> int:
    """Get request size limit for an endpoint."""
    if "/upload" in endpoint or "/files" in endpoint:
        return REQUEST_SIZE_LIMITS["upload"]
    elif "/chat" in endpoint or "/completion" in endpoint:
        return REQUEST_SIZE_LIMITS["chat"]
    return REQUEST_SIZE_LIMITS["default"]


# ============================================================
# SECURITY AUDIT LOGGING
# ============================================================

class SecurityEventType(str):
    """Security event types for audit logging."""
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGIN_2FA_SUCCESS = "login_2fa_success"
    LOGIN_2FA_FAILURE = "login_2fa_failure"
    TOKEN_REFRESH = "token_refresh"
    TOKEN_ROTATION = "token_rotation"
    TOKEN_REVOKED = "token_revoked"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    PASSWORD_RESET_COMPLETE = "password_reset_complete"
    EMAIL_VERIFICATION = "email_verification"
    TWO_FA_ENABLE = "2fa_enable"
    TWO_FA_DISABLE = "2fa_disable"
    BACKUP_CODE_USE = "backup_code_use"
    API_KEY_CREATE = "api_key_create"
    API_KEY_REVOKE = "api_key_revoke"
    API_KEY_USE = "api_key_use"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    TOKEN_REUSE_DETECTED = "token_reuse_detected"
    DEVICE_MISMATCH = "device_mismatch"
    BRUTE_FORCE_DETECTED = "brute_force_detected"
    PERMISSION_DENIED = "permission_denied"
    ADMIN_ACTION = "admin_action"


def log_security_event(
    event_type: SecurityEventType,
    user_id: UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict | None = None,
    severity: str = "info",
) -> None:
    """
    Log a security event for audit trail.

    In production, this should write to a dedicated audit log
    (database table, SIEM, or structured logging).
    """
    import structlog
    logger = structlog.get_logger("security.audit")

    event = {
        "event_type": event_type,
        "timestamp": datetime.now(UTC).isoformat(),
        "severity": severity,
        "user_id": str(user_id) if user_id else None,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "details": details or {},
    }

    if severity in ("warning", "error", "critical"):
        logger.warning("security_event", **event)
    else:
        logger.info("security_event", **event)


# ============================================================
# PASSWORD BREACH CHECKING (HaveIBeenPwned)
# ============================================================

async def check_password_breach(password: str) -> tuple[bool, int]:
    """
    Check if password appears in known breaches using HaveIBeenPwned API.

    Uses k-anonymity model: sends only first 5 chars of SHA-1 hash.

    Returns:
        Tuple of (found_in_breach, count)
    """
    import httpx

    # Hash password with SHA-1
    sha1_hash = hashlib.sha1(password.encode()).hexdigest().upper()
    prefix = sha1_hash[:5]
    suffix = sha1_hash[5:]

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"https://api.pwnedpasswords.com/range/{prefix}")
            if response.status_code == 200:
                for line in response.text.splitlines():
                    hash_suffix, count = line.split(":")
                    if hash_suffix == suffix:
                        return True, int(count)
    except Exception:
        # Fail open - don't block on API failure
        pass

    return False, 0


# ============================================================
# IMPORTS
# ============================================================

import base64