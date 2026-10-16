from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Base de datos
    database_url: str = "postgresql://postgres:postgres@localhost:5432/remaket"

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expires_in_seconds: int = 86400

    # API
    api_port: int = 4004
    web_url: str = "http://localhost:3003"

    # SMTP
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = "no-reply@remaket.local"

    # MinIO
    minio_endpoint: str = "localhost"
    minio_port: int = 9000
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "remaket"

    # Upload
    max_upload_size_mb: int = 50

    # Seed demo
    default_admin_email: str = "admin@remaket.local"
    default_admin_password: str = "ChangeMe123!"
    default_teacher_email: str = "teacher@remaket.local"
    default_teacher_password: str = "ChangeMe123!"
    default_student_email: str = "student@remaket.local"
    default_student_password: str = "ChangeMe123!"

    # Server-to-server API key (para hooks de servidores externos)
    server_api_key: str = "change-me-in-production"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
