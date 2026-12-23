"""MFA primitives for CloudPilot AI."""

import base64
import hashlib
import hmac
import io
import json
import os
import secrets
import time

import jwt
import pyotp
import qrcode
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from src.api.database import get_connection


CHALLENGE_TTL_SECONDS = 300
CHALLENGE_MAX_ATTEMPTS = 5
RECOVERY_CODE_COUNT = 10
TOTP_INTERVAL = 30
TOTP_DIGITS = 6


def _fernet():
    key = os.getenv("CP_MFA_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("CP_MFA_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError("CP_MFA_ENCRYPTION_KEY is invalid") from exc


def _jwt_secret():
    from src.api.auth import get_auth_config
    return get_auth_config()[2]


def _account_key(identity):
    if identity.get("role") == "SUPER_ADMIN":
        return "SUPER_ADMIN:" + identity["username"]
    if identity.get("role") in {"OWNER", "USER"} and identity.get("user_id"):
        return "USER:" + identity["user_id"]
    raise ValueError("Unsupported MFA identity")


def initialize_mfa_tables():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_mfa_credentials (
                account_key TEXT PRIMARY KEY,
                secret_encrypted TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 0,
                last_totp_counter INTEGER NOT NULL DEFAULT -1,
                enrollment_expires_at INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_mfa_recovery_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_key TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                used_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_mfa_recovery_account
            ON cp_mfa_recovery_codes(account_key)
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS cp_mfa_challenges (
                jti_hash TEXT PRIMARY KEY,
                account_key TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)
        columns = {
            row["name"] for row in connection.execute(
                "PRAGMA table_info(cp_mfa_challenges)"
            ).fetchall()
        }
        if "attempts" not in columns:
            connection.execute(
                "ALTER TABLE cp_mfa_challenges "
                "ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_cp_mfa_challenge_expiry
            ON cp_mfa_challenges(expires_at)
        """)


def _now_text():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _hash_recovery_code(code, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", code.encode(), salt, 250000
    )
    return (
        "pbkdf2_sha256$250000$"
        + base64.urlsafe_b64encode(salt).decode()
        + "$"
        + base64.urlsafe_b64encode(digest).decode()
    )


def _verify_recovery_code(code, encoded):
    try:
        algorithm, rounds, salt_text, digest_text = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.pbkdf2_hmac(
            "sha256", code.encode(), salt, int(rounds)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _new_recovery_codes():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(alphabet) for _ in range(16))
        codes.append("-".join((raw[:4], raw[4:8], raw[8:12], raw[12:])))
    return codes


def get_mfa_status(identity):
    account_key = _account_key(identity)
    with get_connection() as connection:
        row = connection.execute("""
            SELECT enabled FROM cp_mfa_credentials
            WHERE account_key = ?
        """, (account_key,)).fetchone()
        remaining = connection.execute("""
            SELECT COUNT(*) AS total
            FROM cp_mfa_recovery_codes
            WHERE account_key = ? AND used_at IS NULL
        """, (account_key,)).fetchone()["total"]

    return {
        "enabled": bool(row and row["enabled"]),
        "recovery_codes_remaining": remaining,
    }


def start_enrollment(identity):
    account_key = _account_key(identity)
    secret = pyotp.random_base32()
    encrypted = _fernet().encrypt(secret.encode()).decode()
    now = _now_text()
    expiry = int(time.time()) + 600

    with get_connection() as connection:
        existing = _get_credential(connection, account_key)
        if existing and existing["enabled"]:
            raise HTTPException(
                409,
                "MFA is already enabled. Disable it before starting a new enrollment."
            )

        connection.execute("""
            INSERT INTO cp_mfa_credentials (
                account_key, secret_encrypted, enabled,
                last_totp_counter, enrollment_expires_at,
                created_at, updated_at
            )
            VALUES (?, ?, 0, -1, ?, ?, ?)
            ON CONFLICT(account_key) DO UPDATE SET
                secret_encrypted = excluded.secret_encrypted,
                enabled = 0,
                last_totp_counter = -1,
                enrollment_expires_at = excluded.enrollment_expires_at,
                updated_at = excluded.updated_at
        """, (account_key, encrypted, expiry, now, now))

    issuer = "CloudPilot AI"
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=identity["username"], issuer_name=issuer
    )

    qr = qrcode.make(uri)
    buffer = io.BytesIO()
    qr.save(buffer, format="PNG")
    qr_data = base64.b64encode(buffer.getvalue()).decode()

    return {
        "secret": secret,
        "otpauth_uri": uri,
        "qr_code": "data:image/png;base64," + qr_data,
        "expires_in": 600,
        "message": "Scan the QR code, then verify a code to enable MFA.",
    }


def _get_credential(connection, account_key):
    return connection.execute("""
        SELECT secret_encrypted, enabled, last_totp_counter,
               enrollment_expires_at
        FROM cp_mfa_credentials
        WHERE account_key = ?
    """, (account_key,)).fetchone()


def _decrypt_secret(encrypted):
    try:
        return _fernet().decrypt(encrypted.encode()).decode()
    except (InvalidToken, ValueError):
        raise RuntimeError("Unable to decrypt MFA credential")


def _matching_totp_counter(secret, code, last_counter=-1):
    if not isinstance(code, str) or not code.isdigit() or len(code) != 6:
        return None

    totp = pyotp.TOTP(secret, digits=TOTP_DIGITS, interval=TOTP_INTERVAL)
    current = int(time.time()) // TOTP_INTERVAL

    for counter in (current - 1, current, current + 1):
        if counter <= last_counter:
            continue
        expected = totp.generate_otp(counter)
        if hmac.compare_digest(expected, code):
            return counter
    return None


def confirm_enrollment(identity, code):
    account_key = _account_key(identity)
    with get_connection() as connection:
        row = _get_credential(connection, account_key)
        if not row or row["enabled"]:
            raise HTTPException(400, "MFA enrollment is not pending")
        if not row["enrollment_expires_at"] or row["enrollment_expires_at"] < int(time.time()):
            raise HTTPException(400, "MFA enrollment has expired")

        secret = _decrypt_secret(row["secret_encrypted"])
        counter = _matching_totp_counter(secret, code)
        if counter is None:
            raise HTTPException(400, "Invalid authenticator code")

        codes = _new_recovery_codes()
        now = _now_text()
        connection.execute("""
            UPDATE cp_mfa_credentials
            SET enabled = 1, last_totp_counter = ?,
                enrollment_expires_at = NULL, updated_at = ?
            WHERE account_key = ?
        """, (counter, now, account_key))
        connection.execute("""
            DELETE FROM cp_mfa_recovery_codes WHERE account_key = ?
        """, (account_key,))
        connection.executemany("""
            INSERT INTO cp_mfa_recovery_codes
                (account_key, code_hash, created_at)
            VALUES (?, ?, ?)
        """, [
            (account_key, _hash_recovery_code(item), now)
            for item in codes
        ])

    return {
        "enabled": True,
        "recovery_codes": codes,
        "message": "MFA enabled. Save these recovery codes now; they will not be shown again.",
    }


def create_login_challenge(identity):
    account_key = _account_key(identity)
    now = int(time.time())
    jti = secrets.token_urlsafe(32)
    expires = now + CHALLENGE_TTL_SECONDS
    token = jwt.encode({
        "sub": account_key,
        "identity": identity,
        "iat": now,
        "exp": expires,
        "jti": jti,
        "purpose": "mfa_login",
    }, _jwt_secret(), algorithm="HS256")

    jti_hash = hashlib.sha256(jti.encode()).hexdigest()
    with get_connection() as connection:
        connection.execute("""
            DELETE FROM cp_mfa_challenges WHERE expires_at < ?
        """, (now,))
        connection.execute("""
            INSERT INTO cp_mfa_challenges
                (jti_hash, account_key, expires_at, created_at)
            VALUES (?, ?, ?, ?)
        """, (jti_hash, account_key, expires, _now_text()))

    return {
        "mfa_required": True,
        "challenge_token": token,
        "expires_in": CHALLENGE_TTL_SECONDS,
        "message": "Enter your authenticator code or a recovery code.",
    }


def verify_login_challenge(challenge_token, code, return_method=False):
    try:
        payload = jwt.decode(
            challenge_token,
            _jwt_secret(),
            algorithms=["HS256"],
            options={"require": ["sub", "iat", "exp", "jti"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401, "MFA challenge is invalid or expired")

    if payload.get("purpose") != "mfa_login":
        raise HTTPException(401, "Invalid MFA challenge")

    identity = payload.get("identity")
    if not isinstance(identity, dict):
        raise HTTPException(401, "Invalid MFA challenge")

    account_key = _account_key(identity)
    if not hmac.compare_digest(account_key, payload.get("sub", "")):
        raise HTTPException(401, "Invalid MFA challenge")

    jti_hash = hashlib.sha256(payload["jti"].encode()).hexdigest()
    now = int(time.time())
    failure_message = None

    with get_connection() as connection:
        challenge = connection.execute(
            "SELECT account_key, expires_at, attempts "
            "FROM cp_mfa_challenges WHERE jti_hash = ?",
            (jti_hash,),
        ).fetchone()

        if (
            not challenge
            or challenge["expires_at"] < now
            or challenge["account_key"] != account_key
        ):
            raise HTTPException(
                401, "MFA challenge has expired or was already used"
            )

        if challenge["attempts"] >= CHALLENGE_MAX_ATTEMPTS:
            connection.execute(
                "DELETE FROM cp_mfa_challenges WHERE jti_hash = ?",
                (jti_hash,),
            )
            failure_message = "Too many incorrect MFA attempts"
        else:
            credential = _get_credential(connection, account_key)
            if not credential or not credential["enabled"]:
                raise HTTPException(
                    401, "MFA is not enabled for this account"
                )

            secret = _decrypt_secret(credential["secret_encrypted"])
            counter = _matching_totp_counter(
                secret, code, credential["last_totp_counter"]
            )
            matched_id = None
            verification_method = "totp" if counter is not None else None

            if counter is None:
                rows = connection.execute(
                    "SELECT id, code_hash FROM cp_mfa_recovery_codes "
                    "WHERE account_key = ? AND used_at IS NULL",
                    (account_key,),
                ).fetchall()

                normalized = code.strip().upper()
                for row in rows:
                    if _verify_recovery_code(normalized, row["code_hash"]):
                        matched_id = row["id"]
                        break

                if matched_id is not None:
                    verification_method = "recovery_code"
                    cursor = connection.execute(
                        "UPDATE cp_mfa_recovery_codes SET used_at = ? "
                        "WHERE id = ? AND used_at IS NULL",
                        (_now_text(), matched_id),
                    )
                    if cursor.rowcount != 1:
                        matched_id = None

            if counter is None and matched_id is None:
                attempts = challenge["attempts"] + 1
                if attempts >= CHALLENGE_MAX_ATTEMPTS:
                    connection.execute(
                        "DELETE FROM cp_mfa_challenges WHERE jti_hash = ?",
                        (jti_hash,),
                    )
                    failure_message = "Too many incorrect MFA attempts"
                else:
                    connection.execute(
                        "UPDATE cp_mfa_challenges SET attempts = ? "
                        "WHERE jti_hash = ?",
                        (attempts, jti_hash),
                    )
                    failure_message = (
                        "Invalid authenticator or recovery code"
                    )
            else:
                if counter is not None:
                    connection.execute(
                        "UPDATE cp_mfa_credentials "
                        "SET last_totp_counter = ?, updated_at = ? "
                        "WHERE account_key = ?",
                        (counter, _now_text(), account_key),
                    )

                connection.execute(
                    "DELETE FROM cp_mfa_challenges WHERE jti_hash = ?",
                    (jti_hash,),
                )

    if failure_message:
        raise HTTPException(401, failure_message)

    if return_method:
        return identity, verification_method
    return identity
