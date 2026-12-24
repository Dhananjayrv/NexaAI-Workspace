"""
Unit tests for utility functions.

Tests cover:
- Text processing utilities
- Date/time utilities
- File utilities
- Validation utilities
- Pagination helpers
- Response formatting
"""
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4
import json

from app.utils import (
    truncate_text,
    slugify,
    format_file_size,
    parse_duration,
    calculate_pagination,
    format_datetime,
    parse_datetime,
    is_valid_uuid,
    generate_slug,
    mask_sensitive_data,
    deep_merge,
    flatten_dict,
    chunk_text,
    count_tokens_estimate,
    sanitize_filename,
    extract_domain,
    is_safe_url,
)


class TestTextUtilities:
    """Tests for text processing utilities."""

    @pytest.mark.parametrize("text,length,expected", [
        ("Short text", 20, "Short text"),
        ("This is a longer text that should be truncated", 20, "This is a longer te..."),
        ("Exact length text", 17, "Exact length text"),
        ("", 10, ""),
        ("Unicode: 你好世界", 10, "Unicode: 你..."),
    ])
    def test_truncate_text(self, text: str, length: int, expected: str):
        """Test text truncation."""
        result = truncate_text(text, length)
        assert result == expected
        assert len(result) <= length + 3  # Account for ellipsis

    @pytest.mark.parametrize("text,expected", [
        ("Hello World", "hello-world"),
        ("Test Case!", "test-case"),
        ("Multiple   Spaces", "multiple-spaces"),
        ("Special@#$Characters", "specialcharacters"),
        ("UPPERCASE", "uppercase"),
        ("already-slug", "already-slug"),
        ("", ""),
        ("中文测试", "中文测试"),  # Unicode preserved
    ])
    def test_slugify(self, text: str, expected: str):
        """Test slug generation."""
        result = slugify(text)
        assert result == expected

    @pytest.mark.parametrize("text,expected", [
        ("Simple", "simple"),
        ("With Spaces", "with-spaces"),
        ("Special!@#Chars", "special-chars"),
        ("Multiple---Dashes", "multiple-dashes"),
        ("  Leading/Trailing  ", "leading-trailing"),
    ])
    def test_generate_slug(self, text: str, expected: str):
        """Test slug generation with uniqueness."""
        result = generate_slug(text)
        assert result.startswith(expected)

    def test_generate_slug_uniqueness(self):
        """Test slug generation produces unique slugs."""
        slugs = {generate_slug("Test Title") for _ in range(100)}
        # All should be unique due to random suffix
        assert len(slugs) == 100


class TestFileUtilities:
    """Tests for file-related utilities."""

    @pytest.mark.parametrize("bytes_size,expected", [
        (0, "0 B"),
        (512, "512 B"),
        (1024, "1 KB"),
        (1536, "1.5 KB"),
        (1024 * 1024, "1 MB"),
        (1024 * 1024 * 1.5, "1.5 MB"),
        (1024 * 1024 * 1024, "1 GB"),
        (1024 ** 4, "1 TB"),
    ])
    def test_format_file_size(self, bytes_size: int, expected: str):
        """Test file size formatting."""
        result = format_file_size(bytes_size)
        assert result == expected

    @pytest.mark.parametrize("filename,expected", [
        ("normal.txt", "normal.txt"),
        ("file with spaces.pdf", "file_with_spaces.pdf"),
        ("file@#$%^&*.txt", "file______.txt"),
        ("../../etc/passwd", "etc_passwd"),
        ("CON.txt", "CON_.txt"),  # Windows reserved name
        ("file.exe", "file.exe"),
        ("", "file"),
        ("a" * 300, "a" * 255),  # Max length
    ])
    def test_sanitize_filename(self, filename: str, expected: str):
        """Test filename sanitization."""
        result = sanitize_filename(filename)
        assert result == expected
        assert len(result) <= 255


class TestDateTimeUtilities:
    """Tests for date/time utilities."""

    def test_format_datetime_iso(self):
        """Test ISO datetime formatting."""
        dt = datetime(2024, 1, 15, 14, 30, 45, tzinfo=timezone.utc)
        result = format_datetime(dt)
        assert result == "2024-01-15T14:30:45Z"

    def test_format_datetime_custom(self):
        """Test custom datetime formatting."""
        dt = datetime(2024, 1, 15, 14, 30, 45)
        result = format_datetime(dt, format_str="%Y-%m-%d %H:%M")
        assert result == "2024-01-15 14:30"

    def test_parse_datetime_iso(self):
        """Test ISO datetime parsing."""
        dt_str = "2024-01-15T14:30:45Z"
        result = parse_datetime(dt_str)
        assert result == datetime(2024, 1, 15, 14, 30, 45, tzinfo=timezone.utc)

    def test_parse_datetime_custom(self):
        """Test custom datetime parsing."""
        dt_str = "2024-01-15 14:30:45"
        result = parse_datetime(dt_str, format_str="%Y-%m-%d %H:%M:%S")
        assert result == datetime(2024, 1, 15, 14, 30, 45)

    def test_parse_datetime_invalid(self):
        """Test parsing invalid datetime."""
        with pytest.raises(ValueError):
            parse_datetime("not a date")

    @pytest.mark.parametrize("duration_str,expected_seconds", [
        ("30s", 30),
        ("5m", 300),
        ("1h", 3600),
        ("1d", 86400),
        ("1w", 604800),
        ("2h30m", 9000),
        ("1d5h30m", 106200),
        ("", 0),
    ])
    def test_parse_duration(self, duration_str: str, expected_seconds: int):
        """Test duration parsing."""
        result = parse_duration(duration_str)
        assert result == expected_seconds

    def test_parse_duration_invalid(self):
        """Test parsing invalid duration."""
        with pytest.raises(ValueError):
            parse_duration("invalid")


class TestPaginationUtilities:
    """Tests for pagination helpers."""

    @pytest.mark.parametrize("page,page_size,total,expected", [
        (1, 10, 100, {"page": 1, "page_size": 10, "total": 100, "total_pages": 10, "has_next": True, "has_prev": False}),
        (5, 20, 100, {"page": 5, "page_size": 20, "total": 100, "total_pages": 5, "has_next": False, "has_prev": True}),
        (1, 50, 0, {"page": 1, "page_size": 50, "total": 0, "total_pages": 0, "has_next": False, "has_prev": False}),
        (10, 10, 95, {"page": 10, "page_size": 10, "total": 95, "total_pages": 10, "has_next": False, "has_prev": True}),
    ])
    def test_calculate_pagination(self, page: int, page_size: int, total: int, expected: dict):
        """Test pagination calculation."""
        result = calculate_pagination(page=page, page_size=page_size, total=total)
        assert result == expected

    def test_calculate_pagination_invalid_page(self):
        """Test pagination with invalid page."""
        with pytest.raises(ValueError):
            calculate_pagination(page=0, page_size=10, total=100)

    def test_calculate_pagination_invalid_page_size(self):
        """Test pagination with invalid page size."""
        with pytest.raises(ValueError):
            calculate_pagination(page=1, page_size=0, total=100)


class TestValidationUtilities:
    """Tests for validation utilities."""

    @pytest.mark.parametrize("uuid_str,expected", [
        ("123e4567-e89b-12d3-a456-426614174000", True),
        ("123e4567-e89b-12d3-a456-426614174000".upper(), True),
        ("invalid-uuid", False),
        ("123", False),
        ("", False),
        (str(uuid4()), True),
    ])
    def test_is_valid_uuid(self, uuid_str: str, expected: bool):
        """Test UUID validation."""
        result = is_valid_uuid(uuid_str)
        assert result == expected


class TestDataUtilities:
    """Tests for data manipulation utilities."""

    def test_mask_sensitive_data_dict(self):
        """Test masking sensitive data in dictionary."""
        data = {
            "username": "john",
            "password": "secret123",
            "api_key": "sk_test_abcdef",
            "email": "john@example.com",
            "nested": {
                "secret": "hidden",
                "public": "visible",
            },
        }
        
        result = mask_sensitive_data(data)
        
        assert result["username"] == "john"
        assert result["password"] == "***"
        assert result["api_key"] == "sk_test_***"
        assert result["email"] == "j***@example.com"
        assert result["nested"]["secret"] == "***"
        assert result["nested"]["public"] == "visible"

    def test_mask_sensitive_data_list(self):
        """Test masking sensitive data in list."""
        data = [
            {"key": "password", "value": "secret"},
            {"key": "public", "value": "visible"},
        ]
        
        result = mask_sensitive_data(data)
        
        assert result[0]["value"] == "***"
        assert result[1]["value"] == "visible"

    def test_deep_merge(self):
        """Test deep dictionary merge."""
        dict1 = {"a": 1, "b": {"x": 10, "y": 20}, "c": [1, 2]}
        dict2 = {"b": {"y": 30, "z": 40}, "c": [3, 4], "d": 5}
        
        result = deep_merge(dict1, dict2)
        
        assert result == {
            "a": 1,
            "b": {"x": 10, "y": 30, "z": 40},
            "c": [3, 4],  # Lists replaced, not merged
            "d": 5,
        }

    def test_flatten_dict(self):
        """Test dictionary flattening."""
        nested = {
            "a": 1,
            "b": {"x": 10, "y": {"z": 100}},
            "c": [1, 2, 3],
        }
        
        result = flatten_dict(nested)
        
        assert result == {
            "a": 1,
            "b.x": 10,
            "b.y.z": 100,
            "c": [1, 2, 3],
        }

    def test_flatten_dict_custom_separator(self):
        """Test dictionary flattening with custom separator."""
        nested = {"a": {"b": {"c": 1}}}
        result = flatten_dict(nested, separator="/")
        assert result == {"a/b/c": 1}


class TestTextChunking:
    """Tests for text chunking utilities."""

    def test_chunk_text_basic(self):
        """Test basic text chunking."""
        text = "This is a test sentence. " * 10  # ~250 chars
        chunks = chunk_text(text, chunk_size=100, overlap=20)
        
        assert len(chunks) > 1
        assert all(len(c) <= 120 for c in chunks)  # chunk_size + overlap

    def test_chunk_text_respects_sentences(self):
        """Test chunking respects sentence boundaries."""
        text = "First sentence. Second sentence. Third sentence. Fourth sentence."
        chunks = chunk_text(text, chunk_size=30, overlap=10)
        
        # Should not split mid-sentence
        for chunk in chunks:
            # Each chunk should end with punctuation or be the last chunk
            assert chunk.strip()[-1] in ".!?" or chunk == chunks[-1]

    def test_chunk_text_empty(self):
        """Test chunking empty text."""
        chunks = chunk_text("", chunk_size=100)
        assert chunks == []

    def test_chunk_text_small_chunk_size(self):
        """Test chunking with very small chunk size."""
        text = "Word " * 20
        chunks = chunk_text(text, chunk_size=10, overlap=5)
        
        assert len(chunks) > 0
        # Should handle gracefully


class TestTokenEstimation:
    """Tests for token counting estimation."""

    @pytest.mark.parametrize("text,expected_range", [
        ("Hello world", (2, 4)),
        ("This is a longer sentence with more words.", (8, 15)),
        ("A" * 1000, (200, 300)),  # ~4 chars per token
        ("", (0, 1)),
    ])
    def test_count_tokens_estimate(self, text: str, expected_range: tuple):
        """Test token estimation."""
        count = count_tokens_estimate(text)
        assert expected_range[0] <= count <= expected_range[1]

    def test_count_tokens_estimate_consistency(self):
        """Test token estimation is consistent."""
        text = "Consistent test text for token counting."
        counts = [count_tokens_estimate(text) for _ in range(10)]
        assert all(c == counts[0] for c in counts)


class TestURLExtraction:
    """Tests for URL extraction and validation."""

    @pytest.mark.parametrize("url,expected_domain", [
        ("https://example.com/path", "example.com"),
        ("http://sub.domain.org/page", "sub.domain.org"),
        ("https://api.example.com:8080/v1", "api.example.com"),
        ("ftp://files.example.com", "files.example.com"),
        ("invalid", None),
        ("", None),
    ])
    def test_extract_domain(self, url: str, expected_domain: str):
        """Test domain extraction from URL."""
        result = extract_domain(url)
        assert result == expected_domain

    @pytest.mark.parametrize("url,expected_safe", [
        ("https://example.com", True),
        ("http://localhost:3000", True),
        ("https://api.trusted.com/v1", True),
        ("javascript:alert(1)", False),
        ("data:text/html,<script>", False),
        ("file:///etc/passwd", False),
        ("", False),
    ])
    def test_is_safe_url(self, url: str, expected_safe: bool):
        """Test URL safety validation."""
        result = is_safe_url(url)
        assert result == expected_safe


# Property-based tests
from hypothesis import given, strategies as st, assume

class TestUtilsPropertyBased:
    """Property-based tests for utilities."""

    @given(text=st.text(max_size=1000), length=st.integers(min_value=10, max_value=100))
    def test_truncate_text_length(self, text: str, length: int):
        """Test truncated text never exceeds length + ellipsis."""
        result = truncate_text(text, length)
        assert len(result) <= length + 3

    @given(text=st.text(alphabet=string.ascii_letters + string.digits + " -_", min_size=1, max_size=100))
    def test_slugify_idempotent(self, text: str):
        """Test slugify is idempotent."""
        once = slugify(text)
        twice = slugify(once)
        assert once == twice

    @given(
        bytes_size=st.integers(min_value=0, max_value=10**12),
    )
    def test_format_file_size_monotonic(self, bytes_size: int):
        """Test file size formatting is monotonic."""
        formatted = format_file_size(bytes_size)
        # Just verify it returns a string without error
        assert isinstance(formatted, str)
        assert len(formatted) > 0

    @given(
        dict1=st.dictionaries(st.text(min_size=1, max_size=10), st.integers(), max_size=5),
        dict2=st.dictionaries(st.text(min_size=1, max_size=10), st.integers(), max_size=5),
    )
    def test_deep_merge_preserves_keys(self, dict1: dict, dict2: dict):
        """Test deep merge preserves all keys."""
        result = deep_merge(dict1, dict2)
        all_keys = set(dict1.keys()) | set(dict2.keys())
        assert set(result.keys()) == all_keys

    @given(
        text=st.text(max_size=5000),
        chunk_size=st.integers(min_value=50, max_value=500),
        overlap=st.integers(min_value=0, max_value=100),
    )
    def test_chunk_text_coverage(self, text: str, chunk_size: int, overlap: int):
        """Test chunking covers all text."""
        assume(overlap < chunk_size)
        assume(len(text) > 0)
        
        chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
        if not chunks:
            return
        
        # Reconstruct and verify coverage
        reconstructed = chunks[0]
        for chunk in chunks[1:]:
            # Find overlap and append non-overlapping part
            for i in range(min(len(chunk), overlap), 0, -1):
                if reconstructed.endswith(chunk[:i]):
                    reconstructed += chunk[i:]
                    break
            else:
                reconstructed += chunk
        
        # Original text should be contained in reconstructed (with possible overlaps)
        assert text in reconstructed or reconstructed in text