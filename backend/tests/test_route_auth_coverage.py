"""Mọi route phải từ chối request không có token, trừ danh sách công khai có chủ đích.

Chặn tình huống thêm route mới (từ nhánh của nhóm) mà quên @jwt_required / @role_required."""

import re

import pytest

import app as app_module

# Route công khai có chủ đích (đăng nhập, đăng ký, xác minh email, quên mật khẩu, kiểm tra sống).
PUBLIC_PREFIXES = (
    "/auth/login",
    "/auth/register",
    "/auth/verification/",
    "/auth/password/",
    "/auth/email/check",
    "/auth/activity",  # ghi lượt nhấp, công khai có chủ đích (best effort)
)
PUBLIC_EXACT = {"/", "/health", "/ready", "/test-db", "/static/<path:filename>"}


def _rules():
    for rule in app_module.app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            yield rule.rule, method


def _is_public(path):
    return path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIXES)


def _fill(path):
    return re.sub(r"<[^>]+>", "00000000-0000-0000-0000-000000000001", path)


RULES = sorted(set(_rules()))


@pytest.mark.parametrize("path,method", [r for r in RULES if not _is_public(r[0])], ids=lambda v: str(v))
def test_protected_route_rejects_anonymous(client, path, method):
    response = client.open(_fill(path), method=method)
    assert response.status_code in (401, 403), f"{method} {path} trả {response.status_code} khi không có token"


def test_public_allowlist_has_no_stale_entries():
    paths = [r[0] for r in RULES]
    for prefix in PUBLIC_PREFIXES:
        assert any(p.startswith(prefix) for p in paths), f"{prefix} không còn route nào"
