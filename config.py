"""Đọc cấu hình từ biến môi trường (file .env). Không ghi mật khẩu trong code."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def database_url():
    """Có DB_HOST thì dùng RDS MySQL, không có thì dùng file SQLite để chạy thử."""
    if not os.getenv("DB_HOST"):
        return f"sqlite:///{BASE_DIR / 'local.db'}"
    return URL.create(
        "mysql+pymysql",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "smartalbum"),
        query={"charset": "utf8mb4"},
    )


class Config:
    # AWS: có tên bucket nghĩa là chạy thật, để trống là chế độ chạy thử
    S3_BUCKET = os.getenv("S3_BUCKET", "")
    AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
    LOCAL_UPLOADS = BASE_DIR / "uploads"

    SQLALCHEMY_DATABASE_URI = database_url()
    # RDS có thể ngắt kết nối nhàn rỗi, nên kiểm tra trước khi dùng lại
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    # Mã hóa đường truyền tới RDS bằng chứng chỉ của AWS
    if os.getenv("DB_SSL_CA"):
        SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"ssl": {"ca": os.environ["DB_SSL_CA"]}}

    # Khóa ký cookie đăng nhập. Khi chạy thật bắt buộc đặt trong .env
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    MAX_IMAGE_BYTES = 5 * 1024 * 1024                  # doc F2: tối đa 5 MB
    MAX_CONTENT_LENGTH = MAX_IMAGE_BYTES + 100 * 1024  # cộng phần đầu của form
    MIN_CONFIDENCE = 80                                # doc mục 5
    MAX_LABELS = 10
