
import os
import re
from urllib.parse import urlsplit

from flask import Flask, jsonify, request
from flask_jwt_extended import JWTManager
from sqlalchemy import text

from config import Config
from extensions import db
from audit_service import record_request_activity
from routes import route_blueprints

_LAN_HOST_RE = re.compile(
    r"^(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})$"
)
_CLOUD_PREVIEW_HOST_RE = re.compile(
    r"^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.(vercel\.app|trycloudflare\.com)$"
)


app = Flask(__name__)
app.config.from_object(Config)
app.config["MAX_CONTENT_LENGTH"] = 21 * 1024 * 1024

# Đứng sau Cloudflare Tunnel/reverse proxy: mọi request tới từ 127.0.0.1 nên giới hạn tốc độ theo IP
# (đăng nhập, đăng ký...) sẽ gộp tất cả người dùng làm một. TRUST_PROXY=1 -> đọc IP thật từ
# X-Forwarded-For. CHỈ bật khi Flask chỉ nhận request qua proxy (nếu mở thẳng ra mạng thì IP giả được).
if os.getenv("TRUST_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0)

# Initialize extensions
db.init_app(app)
jwt_manager = JWTManager(app)


@jwt_manager.token_verification_loader
def only_internal_routes_accept_service_tokens(jwt_header, jwt_data):
    """Token của ai-service (role "service" / type "internal") chỉ có giá trị ở /internal/...;
    các route thường (kể cả chỉ dùng @jwt_required()) coi nó là không hợp lệ (401)."""
    if jwt_data.get("role") == "service" or jwt_data.get("type") == "internal":
        return request.path.startswith("/internal/")
    return True

# Register existing route blueprints
for route_blueprint in route_blueprints:
    app.register_blueprint(route_blueprint)


def _is_dynamic_allowed_origin(origin: str) -> bool:
    """Origin phụ ngoài FRONTEND_ORIGIN. Mặc định TẮT cả hai (an toàn hơn bản của nhóm bật LAN mặc định):
    ALLOW_LAN_ORIGINS=1 cho localhost/mạng nội bộ (thử bằng điện thoại cùng Wi-Fi);
    ALLOW_CLOUD_PREVIEW_ORIGINS=1 cho *.vercel.app và *.trycloudflare.com."""
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if os.getenv("ALLOW_LAN_ORIGINS", "0").strip().lower() in ("1", "true", "yes") and _LAN_HOST_RE.match(host):
        return True
    if os.getenv("ALLOW_CLOUD_PREVIEW_ORIGINS", "0").strip().lower() in ("1", "true", "yes") and _CLOUD_PREVIEW_HOST_RE.match(host):
        return True
    return False


@app.after_request
def add_cors_headers(response):
    configured_origin = app.config["FRONTEND_ORIGIN"].rstrip("/")
    allowed_origins = {configured_origin}
    configured_url = urlsplit(configured_origin)

    if configured_url.hostname in ("localhost", "127.0.0.1"):
        alternate_host = (
            "127.0.0.1"
            if configured_url.hostname == "localhost"
            else "localhost"
        )
        alternate_origin = f"{configured_url.scheme}://{alternate_host}"

        if configured_url.port:
            alternate_origin += f":{configured_url.port}"

        allowed_origins.add(alternate_origin)

    origin = request.headers.get("Origin")

    if origin and (origin in allowed_origins or _is_dynamic_allowed_origin(origin)):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.vary.add("Origin")
    elif not origin:
        response.headers["Access-Control-Allow-Origin"] = configured_origin

    response.headers["Access-Control-Allow-Headers"] = (
        "Content-Type, Authorization"
    )
    response.headers["Access-Control-Allow-Methods"] = (
        "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    )

    record_request_activity(response)
    return response


@app.route("/")
def home():
    return jsonify({
        "success": True,
        "message": "ClassBridge Backend is running"
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/ready")
def ready():
    """Sẵn sàng khi truy vấn được DB (dùng cho load balancer / deploy/check-health.ps1)."""
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ready", "database": "ok"})
    except Exception:
        db.session.rollback()
        return jsonify({"status": "unavailable", "database": "error"}), 503


if __name__ == "__main__":
    # Debug chỉ bật khi đặt FLASK_DEBUG=1 (máy dev). Khi triển khai dùng `python serve.py` (waitress).
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
