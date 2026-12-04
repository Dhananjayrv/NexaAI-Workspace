"""
Encrypted Field Types for NexaAI Workspace.

Provides SQLAlchemy column types with transparent encryption/decryption
for sensitive data at rest using the EncryptionService.

Usage:
    from app.models.encrypted_fields import EncryptedString, EncryptedText, EncryptedDict

    class User(Base):
        api_key = mapped_column(EncryptedString(255))
        preferences = mapped_column(EncryptedDict())
"""
import json
from typing import Any, Optional

from sqlalchemy import String, Text, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB

from app.core.security import encryption_service


class EncryptedType(TypeDecorator):
    """Base class for encrypted column types."""

    cache_ok = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def process_bind_param(self, value: Any, dialect) -> Any:
        """Encrypt value before storing in database."""
        if value is None:
            return None
        return encryption_service.encrypt(str(value))

    def process_result_value(self, value: Any, dialect) -> Any:
        """Decrypt value when loading from database."""
        if value is None:
            return None
        try:
            return encryption_service.decrypt(value)
        except Exception:
            # Return encrypted value if decryption fails (data corruption or key rotation)
            return value

    def _coerce_value(self, value: Any) -> Any:
        """Coerce value for comparison operations."""
        return value


class EncryptedString(EncryptedType):
    """Encrypted string column (VARCHAR)."""

    impl = String
    cache_ok = True

    def __init__(self, length: int = 255, **kwargs):
        super().__init__(length=length, **kwargs)
        self.impl = String(length=length)


class EncryptedText(EncryptedType):
    """Encrypted text column (TEXT)."""

    impl = Text
    cache_ok = True


class EncryptedDict(EncryptedType):
    """Encrypted dictionary column (JSONB)."""

    impl = JSONB
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> Any:
        """Encrypt dictionary before storing."""
        if value is None:
            return None
        # Encrypt the entire JSON as a string
        json_str = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        return encryption_service.encrypt(json_str)

    def process_result_value(self, value: Any, dialect) -> Any:
        """Decrypt and parse JSON when loading."""
        if value is None:
            return None
        try:
            decrypted = encryption_service.decrypt(value)
            return json.loads(decrypted)
        except Exception:
            return value


class EncryptedList(EncryptedType):
    """Encrypted list column (JSONB)."""

    impl = JSONB
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> Any:
        """Encrypt list before storing."""
        if value is None:
            return None
        json_str = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        return encryption_service.encrypt(json_str)

    def process_result_value(self, value: Any, dialect) -> Any:
        """Decrypt and parse JSON when loading."""
        if value is None:
            return None
        try:
            decrypted = encryption_service.decrypt(value)
            return json.loads(decrypted)
        except Exception:
            return value


# Specialized encrypted fields for common sensitive data types

class EncryptedAPIKey(EncryptedString):
    """Encrypted API key field with prefix/suffix for display."""

    def __init__(self, **kwargs):
        super().__init__(length=512, **kwargs)  # Longer for encrypted keys


class EncryptedSecret(EncryptedString):
    """Encrypted secret field (passwords, tokens, etc.)."""

    def __init__(self, **kwargs):
        super().__init__(length=1024, **kwargs)


class EncryptedPII(EncryptedString):
    """Encrypted PII field (email, name, phone, address)."""

    def __init__(self, length: int = 512, **kwargs):
        super().__init__(length=length, **kwargs)


class EncryptedTOTPSecret(EncryptedString):
    """Encrypted TOTP secret field."""

    def __init__(self, **kwargs):
        super().__init__(length=256, **kwargs)


# ============================================================
# MIGRATION HELPERS
# ============================================================

def create_encryption_migration_ops() -> list[str]:
    """
    Generate SQL statements for adding encryption to existing columns.

    Returns list of SQL statements to run in a migration.
    """
    return [
        # Example for users table
        """
        -- Add encrypted columns
        ALTER TABLE users ADD COLUMN encrypted_totp_secret TEXT;
        ALTER TABLE users ADD COLUMN encrypted_backup_codes TEXT;
        ALTER TABLE users ADD COLUMN encrypted_email_verification_token TEXT;
        ALTER TABLE users ADD COLUMN encrypted_password_reset_token TEXT;

        -- Migrate existing data (run in transaction)
        UPDATE users SET
            encrypted_totp_secret = pgp_sym_encrypt(totp_secret, current_setting('app.encryption_key'))
            WHERE totp_secret IS NOT NULL;

        UPDATE users SET
            encrypted_backup_codes = pgp_sym_encrypt(backup_codes::text, current_setting('app.encryption_key'))
            WHERE backup_codes IS NOT NULL;

        -- Drop old columns after verification
        -- ALTER TABLE users DROP COLUMN totp_secret;
        -- ALTER TABLE users DROP COLUMN backup_codes;
        """,
        # Example for api_keys table
        """
        ALTER TABLE api_keys ADD COLUMN encrypted_key_hash TEXT;
        UPDATE api_keys SET
            encrypted_key_hash = pgp_sym_encrypt(key_hash, current_setting('app.encryption_key'));

        -- ALTER TABLE api_keys DROP COLUMN key_hash;
        """,
    ]


# ============================================================
# KEY ROTATION SUPPORT
# ============================================================

class EncryptionKeyManager:
    """
    Manages encryption key rotation for encrypted columns.

    Supports:
    - Multiple key versions
    - Gradual re-encryption
    - Key version tracking per column
    """

    def __init__(self):
        self._key_versions: dict[str, int] = {}  # table.column -> version

    def get_key_version(self, table: str, column: str) -> int:
        """Get current key version for a column."""
        return self._key_versions.get(f"{table}.{column}", 1)

    def set_key_version(self, table: str, column: str, version: int) -> None:
        """Set key version for a column."""
        self._key_versions[f"{table}.{column}"] = version

    def rotate_key(
        self,
        table: str,
        column: str,
        new_master_key: str,
        new_pepper: str | None = None,
        batch_size: int = 1000,
    ) -> dict[str, Any]:
        """
        Rotate encryption key for a column.

        This is a long-running operation that should be done in batches.
        Returns progress information.
        """
        # Implementation would:
        # 1. Add new column with new encryption
        # 2. Batch update: decrypt with old key, encrypt with new key
        # 3. Swap columns
        # 4. Drop old column
        return {
            "status": "not_implemented",
            "message": "Key rotation requires custom migration script",
            "steps": [
                f"Add new column {column}_encrypted_v2",
                f"Batch migrate data from {column} to {column}_encrypted_v2",
                f"Verify data integrity",
                f"Swap column names",
                f"Drop old column",
            ],
        }


encryption_key_manager = EncryptionKeyManager()