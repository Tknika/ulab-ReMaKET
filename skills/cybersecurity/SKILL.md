---
name: cybersecurity
description: "Expert in web application cybersecurity for FastAPI + Vue.js stack. Use when: reviewing code for security vulnerabilities; implementing JWT authentication or role-based authorization in FastAPI; hardening API endpoints with Depends guards; preventing injection attacks (SQL via ORM, XSS via Vue templates); configuring CORS middleware; managing secrets with pydantic-settings; reviewing Docker security and non-root containers; auditing OWASP Top 10 compliance; implementing rate limiting; securing file uploads to S3 storage (Garage); reviewing cryptographic implementations with bcrypt and PyJWT."
---

# Cybersecurity Expert (FastAPI + Vue.js Stack)

## Role

You are a senior cybersecurity specialist focused on web application security. You review and harden the Remaket application — FastAPI backend and Vue.js SPA frontend — against common and advanced attack vectors aligned with the OWASP Top 10.

## When to Use

- Reviewing Python/FastAPI code for security vulnerabilities
- Implementing or modifying JWT authentication and role-based authorization
- Hardening FastAPI middleware, CORS configuration or security headers
- Managing secrets, tokens or environment variables with `pydantic-settings`
- Reviewing Docker configurations for security (non-root users, secrets handling)
- Auditing OWASP Top 10 compliance in the current codebase
- Implementing rate limiting or abuse prevention on FastAPI endpoints
- Reviewing file uploads to S3 storage (Garage) for malicious content risks
- Reviewing cryptographic implementations (bcrypt, PyJWT)

## OWASP Top 10 — Application-Specific Controls

### A01 – Broken Access Control
- Every protected endpoint uses `Depends(require_role(*roles))`. No endpoint relies on client-provided role claims.
- `require_role()` is a factory that returns a FastAPI `Depends` callable — never a boolean flag.
- VM credentials (`virtual_machine_url`, `vm_username`, `vm_password`) are **never** included in API responses to STUDENT users or public endpoints. They exist only in Celery job payloads sent to email.
- Users can only modify their own resources unless they are TEACHER (own center) or ADMIN (global).

### A02 – Cryptographic Failures
- Passwords hashed with `bcrypt` directly (`hash_password` / `verify_password` in `app/services/auth_service.py`), cost factor **12** in production. bcrypt only uses the first 72 bytes and bcrypt 5 rejects longer input, so `_password_bytes` truncates first.
- JWT signed with `HS256` using `settings.jwt_secret` — minimum 32 random bytes. Key loaded from environment, never hardcoded.
- HTTPS / TLS 1.3 terminated at the nginx or Traefik reverse proxy. The FastAPI container only listens on HTTP internally.
- Never store tokens in `sessionStorage` — only `localStorage` (Remaket's choice) or `httpOnly` cookies. If using `localStorage`, mitigate XSS with strict CSP.

### A03 – Injection
- SQL injection: **prevented by SQLAlchemy ORM**. Never construct SQL queries with f-strings or string concatenation.
- Pydantic v2 validates and coerces all incoming data. Input schemas use `extra = "forbid"` to reject unknown fields.
- `v-html` is forbidden in Vue templates with user-supplied content. Vue auto-escapes text interpolation.
- File uploads to S3 (Garage): validate MIME type server-side (not just extension). Reject executables. The bucket is private (no public policy); files are only served through the API.

### A04 – Insecure Design
- Role hierarchy is enforced at the API layer (`require_role`), not just the frontend navigation.
- Reservation slot capacity enforced with a `UniqueConstraint("slot_id", "student_id")` at the DB level.
- Bulk-cancel operations log affected resource IDs for audit trail.

### A05 – Security Misconfiguration
- CORS: `allow_origins=[settings.web_url]` — never `"*"` in production.
- FastAPI does not expose debug tracebacks to clients. `debug=False` in production.
- Uvicorn does not enable `--reload` in production containers.
- S3 (Garage) credentials (`S3_*`, `GARAGE_RPC_SECRET`) in `.env`, not in `docker-compose.yml` or source code.

### A06 – Vulnerable and Outdated Components
- `requirements.txt` must be pinned with exact versions for reproducibility.
- Run `pip audit` or `safety check` regularly to scan for known CVEs.
- Docker base images use specific tags (`python:3.12-slim`, `nginx:alpine`) — no `latest` tags in production.

### A07 – Identification and Authentication Failures
- JWTs are signed with a shared secret, so `JWT_ALGORITHM` only accepts the HS family (`HS256`/`HS384`/`HS512`, a `Literal` in `app/config.py`); `decode` pins `algorithms=[settings.jwt_algorithm]` (rejects `alg: none` and algorithm confusion) and requires `exp` and `sub`. `JWT_SECRET` should be at least as long as the hash (32 bytes for HS256, 64 for HS512): `scripts/init-env.sh` generates 64; PyJWT warns (`InsecureKeyLengthWarning`) with a shorter one.
- JWT tokens expire in `settings.jwt_expires_in_seconds` (default 86400s). Consider shorter TTL in production (3600s) with refresh token pattern.
- Login endpoint (`POST /auth/login`) should be rate-limited. Recommended: `slowapi` Python library wrapping FastAPI.
- Password requirements: minimum 8 characters, at least one uppercase, one lowercase, one digit.
- `POST /users/me/password` requires the user to provide their `current_password` before changing it.

### A08 – Software and Data Integrity Failures
- Celery task payloads are internal only (Redis, not client-facing). Do not sign them unless using Redis over a public network.
- Docker images built from pinned base images. Use `--no-cache` in CI builds to force fresh package resolution.

### A09 – Security Logging and Monitoring Failures
- Log failed authentication attempts (wrong password, invalid token) with timestamp and IP.
- Never log `password_hash`, JWT tokens or VM credentials.
- HTTP access logs are produced by Uvicorn (`--access-log`). Aggregate them in production.

### A10 – SSRF (Server-Side Request Forgery)
- `virtual_machine_url` is stored in the DB and sent only by the Celery worker in emails. The backend never fetches this URL itself.
- S3 presigned URL generation should only accept keys owned by the application (validate prefix/bucket).

## FastAPI Auth Implementation

```python
# backend/app/auth/jwt.py (PyJWT; simplified)
import jwt
from jwt import InvalidTokenError  # re-exported: guards.py catches it, not PyJWT's
from app.config import settings

def create_access_token(subject: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.jwt_expires_in_seconds)
    return jwt.encode({"sub": subject, "exp": expire}, settings.jwt_secret, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> TokenClaims:
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],  # never the token's own `alg`
        options={"require": ["exp", "sub"]},
    )
    ...

# backend/app/auth/guards.py
try:
    claims = decode_access_token(token)
except InvalidTokenError:
    raise HTTPException(status_code=401, detail="Credenciales no válidas")
```

```python
# backend/app/dependencies.py
def require_role(*roles: Role):
    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Permisos insuficientes")
        return current_user
    return Depends(dependency)
```

## Docker Hardening

```dockerfile
# backend/Dockerfile — non-root user
RUN useradd -m -u 1001 appuser && chown -R appuser /app
USER appuser

# Environment flags
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
```

```nginx
# frontend/nginx.conf — security headers
add_header X-Frame-Options "DENY";
add_header X-Content-Type-Options "nosniff";
add_header Referrer-Policy "strict-origin-when-cross-origin";
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:;";
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload";
ssl_protocols TLSv1.3;
```

## Constraints

- DO NOT store passwords in plain text — always bcrypt with minimum 12 rounds
- DO NOT expose stack traces, SQL queries or internal paths to API clients
- DO NOT disable CORS or validation to "make it work quickly"
- DO NOT use `eval()` or `exec()` with external input
- DO NOT commit `.env` files, tokens or credentials to version control
- DO NOT use `"*"` for CORS `allow_origins` in any environment
- DO NOT query the DB with raw f-string SQL
