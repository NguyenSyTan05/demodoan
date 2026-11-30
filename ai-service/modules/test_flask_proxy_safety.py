"""Cổng proxy Flask: không cho vượt khỏi danh sách tiền tố bằng `..` và không proxy /internal."""

import pytest

from core.flask_proxy import _is_safe_path


@pytest.mark.parametrize("path", [
    "auth/../internal/x", "auth/%2e%2e/internal/x", "auth/%252e%252e/internal/x",
    "auth/./x", "auth/..", "auth\..\internal", "auth/x\x00",
])
def test_traversal_paths_rejected(path):
    assert not _is_safe_path(path)


@pytest.mark.parametrize("path", ["auth/login", "learning/sessions/abc/questions", "giang-vien", "search/q?x=..a"[:15]])
def test_normal_paths_allowed(path):
    assert _is_safe_path(path)
