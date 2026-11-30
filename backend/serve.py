"""Chạy Flask bằng waitress (máy chủ WSGI dùng được trên Windows) cho demo/triển khai.

    cd backend; python serve.py

Khác `python app.py`: không bật debug, nhiều luồng xử lý. Dùng cùng TRUST_PROXY=1 khi đứng sau
Cloudflare Tunnel (xem deploy/README.md).
"""

import os

from waitress import serve

from app import app

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")  # chỉ nghe nội bộ; tunnel kết nối qua localhost
    port = int(os.getenv("FLASK_PORT", "5000"))
    # Mỗi lần gửi OTP đăng ký giữ một luồng cho cuộc gọi kiểm tra email + SMTP (tối đa vài chục giây): với 8 luồng,
    # chỉ cần vài người đăng ký cùng lúc là các request khác phải xếp hàng. Chỉnh bằng WAITRESS_THREADS.
    threads = max(4, int(os.getenv("WAITRESS_THREADS", "24")))
    serve(app, host=host, port=port, threads=threads)
