"""Administrator authentication and session security for CloudPilot AI."""

import os
import secrets
import threading
import time
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from pwdlib import PasswordHash


password_hash = PasswordHash.recommended()

SESSION_COOKIE = "cp_admin_session"
CSRF_COOKIE = "cp_csrf"
JWT_ALGORITHM = "HS256"

LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 900
LOGIN_ATTEMPT_WINDOW_SECONDS = 900


def validate_login_origin(request: Request):
    """Reject login requests from origins outside the configured allowlist."""
    origin = request.headers.get("origin")

    if not origin or origin == "null":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid request origin",
        )

    def normalize(value):
        try:
            parsed = urlsplit(value)

            if (
                parsed.scheme.lower() not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                return None

            # Validate the port if one is present.
            parsed.port

            return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"

        except ValueError:
            return None

    request_origin = normalize(origin)

    configured_origins = os.getenv("CP_ALLOWED_ORIGINS", "")
    allowed_origins = {
        normalize(item.strip())
        for item in configured_origins.split(",")
        if item.strip()
    }

    allowed_origins.discard(None)

    if not request_origin or not any(
        secrets.compare_digest(request_origin, allowed)
        for allowed in allowed_origins
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted request origin",
        )


class LoginRateLimiter:
    """Thread-safe login limiter with an expiring attempt window."""

    def __init__(self):
        self._attempts = {}
        self._lock = threading.Lock()

    def is_locked(self, client_ip: str) -> bool:
        now = time.monotonic()

        with self._lock:
            self._cleanup(now)
            attempts = self._attempts.get(client_ip)

            return bool(
                attempts
                and attempts["count"] >= LOGIN_MAX_ATTEMPTS
                and now < attempts["locked_until"]
            )

    def record_failure(self, client_ip: str):
        now = time.monotonic()

        with self._lock:
            self._cleanup(now)

            attempts = self._attempts.get(client_ip)

            if attempts is None:
                attempts = {
                    "count": 0,
                    "window_started": now,
                    "locked_until": 0,
                }

            attempts["count"] += 1

            if attempts["count"] >= LOGIN_MAX_ATTEMPTS:
                attempts["locked_until"] = now + LOGIN_LOCKOUT_SECONDS

            self._attempts[client_ip] = attempts

    def record_success(self, client_ip: str):
        with self._lock:
            self._attempts.pop(client_ip, None)

    def _cleanup(self, now: float):
        expired = []

        for ip, attempts in self._attempts.items():
            locked_until = attempts["locked_until"]

            # Never clear an active lockout, even if the original
            # attempt window has already expired.
            if locked_until > now:
                continue

            if locked_until > 0 or (
                now - attempts["window_started"]
                >= LOGIN_ATTEMPT_WINDOW_SECONDS
            ):
                expired.append(ip)

        for ip in expired:
            self._attempts.pop(ip, None)


login_rate_limiter = LoginRateLimiter()


def get_auth_config():
    username = os.getenv("CP_ADMIN_USERNAME")
    password_hash_value = os.getenv("CP_ADMIN_PASSWORD_HASH")
    jwt_secret = os.getenv("CP_JWT_SECRET")

    if not username or not password_hash_value or not jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrator authentication is not configured",
        )

    if len(jwt_secret.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT signing secret must contain at least 32 bytes",
        )

    return username, password_hash_value, jwt_secret


def validate_security_configuration():
    """Fail startup when required security configuration is invalid."""
    username = os.getenv("CP_ADMIN_USERNAME")
    stored_hash = os.getenv("CP_ADMIN_PASSWORD_HASH")
    jwt_secret = os.getenv("CP_JWT_SECRET")

    if not username or not stored_hash or not jwt_secret:
        raise RuntimeError("Administrator authentication configuration is incomplete")

    if not username.strip():
        raise RuntimeError("CP_ADMIN_USERNAME cannot be empty")

    if len(jwt_secret.encode("utf-8")) < 32:
        raise RuntimeError("CP_JWT_SECRET must contain at least 32 bytes")

    # Validate the stored hash format without checking a real password.
    try:
        password_hash.verify("startup-configuration-check", stored_hash)
    except Exception as exc:
        raise RuntimeError("CP_ADMIN_PASSWORD_HASH is invalid") from exc

    cookie_secure = os.getenv("CP_COOKIE_SECURE", "").strip().lower()
    if cookie_secure not in {"true", "false"}:
        raise RuntimeError("CP_COOKIE_SECURE must explicitly be true or false")

    configured_origins = os.getenv("CP_ALLOWED_ORIGINS", "")
    origin_items = [item.strip() for item in configured_origins.split(",")]

    if not configured_origins.strip() or any(not item for item in origin_items):
        raise RuntimeError("CP_ALLOWED_ORIGINS must contain valid origins")

    for origin in origin_items:
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme.lower() in {"http", "https"}
                and bool(parsed.netloc)
                and parsed.username is None
                and parsed.password is None
                and parsed.path in {"", "/"}
                and not parsed.query
                and not parsed.fragment
                and parsed.hostname is not None
            )
            parsed.port
        except ValueError:
            valid = False

        if not valid:
            raise RuntimeError("CP_ALLOWED_ORIGINS contains an invalid origin")

    from cryptography.fernet import Fernet

    key = os.getenv("CP_MFA_ENCRYPTION_KEY", "")
    try:
        Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise RuntimeError("CP_MFA_ENCRYPTION_KEY is invalid") from exc


def authenticate_admin(username: str, password: str) -> bool:
    configured_username, stored_hash, _ = get_auth_config()

    if not secrets.compare_digest(username, configured_username):
        return False

    try:
        return password_hash.verify(password, stored_hash)
    except Exception:
        return False


def create_access_token(username: str):
    from src.api.session_settings import get_session_duration_minutes

    _, _, jwt_secret = get_auth_config()
    session_duration_minutes = get_session_duration_minutes()

    now = datetime.now(timezone.utc)
    csrf_token = secrets.token_urlsafe(32)

    payload = {
        "sub": username,
        "iat": now,
        "exp": now + timedelta(minutes=session_duration_minutes),
        "csrf": csrf_token,
    }

    token = jwt.encode(
        payload,
        jwt_secret,
        algorithm=JWT_ALGORITHM,
    )

    return token, csrf_token


def get_current_admin(request: Request):
    username, _, jwt_secret = get_auth_config()

    token = request.cookies.get(SESSION_COOKIE)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required",
        )

    try:
        payload = jwt.decode(
            token,
            jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp", "csrf"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired administrator session",
        )

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator session",
        )

    token_username = payload.get("sub")
    csrf_token = payload.get("csrf")

    if (
        not isinstance(token_username, str)
        or not isinstance(csrf_token, str)
        or not csrf_token
        or not secrets.compare_digest(token_username, username)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator session",
        )

    return {
        "username": username,
        "csrf": csrf_token,
        "expires_at": payload["exp"],
    }


def require_csrf(
    request: Request,
    admin: dict = Depends(get_current_admin),
):
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get("X-CSRF-Token")

    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
        or not secrets.compare_digest(cookie_token, admin["csrf"])
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )

    return admin


def set_auth_cookies(response, token: str, csrf_token: str):
    from src.api.session_settings import get_session_duration_minutes

    session_max_age = get_session_duration_minutes() * 60
    secure_cookie = os.getenv("CP_COOKIE_SECURE", "true").lower() == "true"

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=session_max_age,
        httponly=True,
        secure=secure_cookie,
        samesite="strict",
        path="/",
    )

    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        max_age=session_max_age,
        httponly=False,
        secure=secure_cookie,
        samesite="strict",
        path="/",
    )


def clear_auth_cookies(response):
    secure_cookie = os.getenv("CP_COOKIE_SECURE", "true").lower() == "true"

    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=secure_cookie,
        samesite="strict",
    )

    response.delete_cookie(
        key=CSRF_COOKIE,
        path="/",
        httponly=False,
        secure=secure_cookie,
        samesite="strict",
    )


# ============================================================
# Multi-role identity authentication
# ============================================================

def authenticate_identity(user_id: str, password: str):
    """Authenticate the environment-based Super Admin or a DB user."""
    from src.api.rbac_manager import get_user_for_auth

    # Preserve the existing environment-based administrator.
    if authenticate_admin(user_id, password):
        return {
            "username": user_id,
            "user_id": None,
            "role": "SUPER_ADMIN",
            "session_version": None,
            "force_password_change": False,
        }

    user = get_user_for_auth(user_id)
    if not user or user.get("status") != "ACTIVE":
        return None

    try:
        valid = password_hash.verify(password, user["password_hash"])
    except Exception:
        valid = False

    if not valid:
        return None

    return {
        "username": user["display_name"],
        "user_id": user["user_id"],
        "role": user["role"],
        "session_version": user["session_version"],
        "force_password_change": bool(user["force_password_change"]),
    }


def create_identity_access_token(identity: dict):
    """Create a session token for Super Admin, Owner, or User."""
    from src.api.session_settings import get_session_duration_minutes

    _, _, jwt_secret = get_auth_config()
    duration = get_session_duration_minutes()
    now = datetime.now(timezone.utc)
    csrf_token = secrets.token_urlsafe(32)

    if identity["role"] == "GUEST":
        from src.api.guest_access import _parse_datetime

        guest_expiry = _parse_datetime(identity["expires_at"])
        token_expiry = min(
            now + timedelta(minutes=duration),
            guest_expiry,
        )
        subject = f"guest:{identity['guest_id']}"
    else:
        token_expiry = now + timedelta(minutes=duration)
        subject = (
            identity["username"]
            if identity["role"] == "SUPER_ADMIN"
            else identity["user_id"]
        )

    payload = {
        "sub": subject,
        "iat": now,
        "exp": token_expiry,
        "csrf": csrf_token,
        "role": identity["role"],
        "user_id": identity.get("user_id"),
        "guest_id": identity.get("guest_id"),
        "session_version": identity.get("session_version"),
        "force_password_change": bool(
            identity.get("force_password_change", False)
        ),
    }

    token = jwt.encode(
        payload,
        jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    return token, csrf_token


def get_current_identity(request: Request):
    """Resolve and validate the current account and its session version."""
    from src.api.rbac_manager import get_user_for_auth

    username, _, jwt_secret = get_auth_config()
    token = request.cookies.get(SESSION_COOKIE)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required",
        )

    try:
        payload = jwt.decode(
            token,
            jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp", "csrf"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session",
        )

    subject = payload.get("sub")
    csrf_token = payload.get("csrf")

    if not isinstance(subject, str) or not isinstance(csrf_token, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session",
        )

    # Guest sessions use their own account table and session version.
    if subject.startswith("guest:"):
        from src.api.guest_access import get_guest_for_session

        guest_id = subject.removeprefix("guest:")
        if not guest_id or payload.get("guest_id") != guest_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid guest session",
            )

        guest = get_guest_for_session(guest_id)
        if not guest:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Guest access has expired or been revoked",
            )

        token_version = payload.get("session_version")
        if (
            not isinstance(token_version, int)
            or token_version != guest["session_version"]
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Guest session revoked. Sign in again.",
            )

        return {
            "username": guest["display_name"],
            "user_id": None,
            "guest_id": guest_id,
            "role": "GUEST",
            "csrf": csrf_token,
            "expires_at": payload["exp"],
            "force_password_change": False,
            "legacy_session": False,
        }

    # Legacy tokens issued before RBAC remain valid for the configured
    # environment administrator only.
    if secrets.compare_digest(subject, username):
        return {
            "username": username,
            "user_id": None,
            "role": "SUPER_ADMIN",
            "csrf": csrf_token,
            "expires_at": payload["exp"],
            "force_password_change": False,
            "legacy_session": True,
        }

    user = get_user_for_auth(subject)
    if not user or user.get("status") != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is disabled or no longer exists",
        )

    token_version = payload.get("session_version")
    if (
        not isinstance(token_version, int)
        or token_version != user["session_version"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked. Please sign in again.",
        )

    if payload.get("user_id") != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid account session",
        )

    if payload.get("role") != user["role"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account role changed. Please sign in again.",
        )

    return {
        "username": user["display_name"],
        "user_id": user["user_id"],
        "role": user["role"],
        "csrf": csrf_token,
        "expires_at": payload["exp"],
        "force_password_change": bool(user["force_password_change"]),
        "legacy_session": False,
    }


def require_identity_csrf(request: Request, identity: dict):
    """Validate CSRF against the active identity's signed session."""
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get("X-CSRF-Token")

    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
        or not secrets.compare_digest(cookie_token, identity["csrf"])
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )
    return identity


def permission_for_request(path: str, method: str, identity: dict):
    """Return the required module permission or raise on denied access."""
    role = identity.get("role")

    if role == "SUPER_ADMIN":
        return None

    if path == "/admin/recycle-bin" or path.startswith("/admin/recycle-bin/"):
        raise HTTPException(
            status_code=403,
            detail="Only the Super Admin can access the Recycle Bin",
        )

    method = method.upper()

    # Guests may use only their personal session endpoints and explicitly
    # assigned application modules. They cannot access administration or
    # password-management endpoints.
    if role == "GUEST":
        if path in {"/auth/me", "/auth/logout"}:
            return None

        if path.startswith("/admin/") or path.startswith("/auth/"):
            raise HTTPException(status_code=403, detail="Access denied")

    # Personal authentication endpoints for non-guest identities.
    if path in {
        "/auth/me",
        "/auth/logout",
        "/auth/change-password",
        "/auth/mfa/status",
        "/auth/mfa/enroll",
        "/auth/mfa/confirm",
    }:
        return None

    # Global session configuration belongs exclusively to Super Admin.
    if path.startswith("/auth/session-settings"):
        raise HTTPException(
            status_code=403,
            detail="Only the Super Admin can manage global session settings",
        )

    # User and group administration is separately scoped by manager methods.
    if path.startswith("/admin/users") or path.startswith("/admin/groups"):
        if role == "OWNER":
            from src.api.rbac_manager import has_permission
            if has_permission(identity, "users:manage"):
                return None
        raise HTTPException(status_code=403, detail="Access denied")

    # Read/write permission map for application modules.
    rules = (
        (("/dashboard", "/metrics"), "dashboard"),
        (("/servers", "/fleet/capacity-intelligence",
          "/servers/availability-intelligence",
          "/servers/reliability-intelligence"), "servers"),
        (("/services",), "services"),
        (("/forecast",), "forecasting"),
        (("/network",), "network"),
        (("/server-incidents", "/incidents"), "incidents"),
        (("/operations",), "operations"),
        (("/notifications",), "notifications"),
        (("/logs",), "logs"),
        (("/observability",), "observability"),
        (("/infrastructure",), "infrastructure"),
        (("/security",), "security"),
        (("/search",), "dashboard"),
    )

    module = None
    for prefixes, candidate in rules:
        if any(path == prefix or path.startswith(prefix + "/")
               for prefix in prefixes):
            module = candidate
            break

    if module is None:
        raise HTTPException(
            status_code=403,
            detail="No permission policy exists for this endpoint",
        )

    action = "read"
    if method in {"POST", "PUT", "PATCH", "DELETE"}:
        action = "write"

    permission = f"{module}:{action}"

    if role == "GUEST":
        from src.api.guest_access import get_guest_permissions

        if permission not in get_guest_permissions(identity.get("guest_id")):
            raise HTTPException(
                status_code=403,
                detail=f"Guest permission required: {permission}",
            )
        return None

    from src.api.rbac_manager import has_permission
    if not has_permission(identity, permission):
        # Acknowledge actions may be delegated separately.
        if (
            module == "incidents"
            and "acknowledge" in path
            and has_permission(identity, "incidents:acknowledge")
        ):
            return None

        raise HTTPException(
            status_code=403,
            detail=f"Permission required: {permission}",
        )

    return None
