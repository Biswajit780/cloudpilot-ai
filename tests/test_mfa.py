import sqlite3

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from src.api import database, mfa


@pytest.fixture
def mfa_environment(tmp_path, monkeypatch):
    db_file = tmp_path / "mfa_test.db"
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_FILE", db_file)

    monkeypatch.setenv("CP_MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("CP_ADMIN_USERNAME", "mfa-test-admin")
    monkeypatch.setenv(
        "CP_ADMIN_PASSWORD_HASH",
        "$argon2id$v=19$m=65536,t=3,p=4$test$test",
    )
    monkeypatch.setenv(
        "CP_JWT_SECRET",
        "mfa-test-jwt-secret-at-least-32-bytes-long",
    )

    mfa.initialize_mfa_tables()

    return db_file


@pytest.fixture
def identity():
    return {
        "username": "mfa-test-admin",
        "user_id": "mfa-test-admin",
        "role": "SUPER_ADMIN",
    }


def enroll(identity):
    enrollment = mfa.start_enrollment(identity)
    secret = enrollment["secret"]
    code = pyotp.TOTP(secret).now()
    result = mfa.confirm_enrollment(identity, code)
    return secret, result["recovery_codes"]


def test_enrollment_encrypts_secret_and_returns_qr(
    mfa_environment, identity
):
    enrollment = mfa.start_enrollment(identity)

    assert enrollment["qr_code"].startswith("data:image/png;base64,")
    assert enrollment["secret"]

    with mfa.get_connection() as connection:
        row = connection.execute("""
            SELECT secret_encrypted FROM cp_mfa_credentials
            WHERE account_key = ?
        """, ("SUPER_ADMIN:mfa-test-admin",)).fetchone()

    assert row["secret_encrypted"] != enrollment["secret"]
    assert mfa._decrypt_secret(row["secret_encrypted"]) == enrollment["secret"]


def test_enrollment_confirmation_enables_mfa(
    mfa_environment, identity
):
    _, recovery_codes = enroll(identity)

    status = mfa.get_mfa_status(identity)

    assert status["enabled"] is True
    assert status["recovery_codes_remaining"] == 10
    assert len(recovery_codes) == 10


def test_enabled_authenticator_cannot_be_replaced(
    mfa_environment, identity
):
    original_secret, _ = enroll(identity)

    with pytest.raises(HTTPException) as error:
        mfa.start_enrollment(identity)

    assert error.value.status_code == 409

    with mfa.get_connection() as connection:
        row = mfa._get_credential(
            connection, "SUPER_ADMIN:mfa-test-admin"
        )

    assert mfa._decrypt_secret(row["secret_encrypted"]) == original_secret
    assert row["enabled"] == 1


def test_totp_replay_is_rejected(
    mfa_environment, identity
):
    secret, _ = enroll(identity)
    totp = pyotp.TOTP(secret)
    next_counter = int(mfa.time.time()) // 30 + 1
    code = totp.generate_otp(next_counter)

    first_challenge = mfa.create_login_challenge(identity)
    verified = mfa.verify_login_challenge(
        first_challenge["challenge_token"], code
    )
    assert verified["username"] == identity["username"]

    second_challenge = mfa.create_login_challenge(identity)

    with pytest.raises(HTTPException) as error:
        mfa.verify_login_challenge(
            second_challenge["challenge_token"], code
        )

    assert error.value.status_code == 401


def test_recovery_code_can_only_be_used_once(
    mfa_environment, identity
):
    _, recovery_codes = enroll(identity)
    recovery_code = recovery_codes[0]

    first_challenge = mfa.create_login_challenge(identity)
    verified = mfa.verify_login_challenge(
        first_challenge["challenge_token"], recovery_code
    )
    assert verified["username"] == identity["username"]
    assert mfa.get_mfa_status(identity)["recovery_codes_remaining"] == 9

    second_challenge = mfa.create_login_challenge(identity)

    with pytest.raises(HTTPException) as error:
        mfa.verify_login_challenge(
            second_challenge["challenge_token"], recovery_code
        )

    assert error.value.status_code == 401


def test_challenge_cannot_be_reused(
    mfa_environment, identity
):
    secret, _ = enroll(identity)
    challenge = mfa.create_login_challenge(identity)
    totp = pyotp.TOTP(secret)
    next_counter = int(mfa.time.time()) // 30 + 1
    code = totp.generate_otp(next_counter)

    mfa.verify_login_challenge(challenge["challenge_token"], code)

    with pytest.raises(HTTPException) as error:
        mfa.verify_login_challenge(challenge["challenge_token"], code)

    assert error.value.status_code == 401


def test_expired_challenge_is_rejected(
    mfa_environment, identity
):
    secret, _ = enroll(identity)
    challenge = mfa.create_login_challenge(identity)

    import hashlib
    import jwt

    payload = jwt.decode(
        challenge["challenge_token"],
        mfa._jwt_secret(),
        algorithms=["HS256"],
    )
    jti_hash = hashlib.sha256(payload["jti"].encode()).hexdigest()

    with mfa.get_connection() as connection:
        connection.execute("""
            UPDATE cp_mfa_challenges
            SET expires_at = 1 WHERE jti_hash = ?
        """, (jti_hash,))

    with pytest.raises(HTTPException) as error:
        mfa.verify_login_challenge(
            challenge["challenge_token"],
            pyotp.TOTP(secret).now(),
        )

    assert error.value.status_code == 401


def test_challenge_is_invalidated_after_five_incorrect_codes(
    mfa_environment, identity
):
    enroll(identity)
    challenge = mfa.create_login_challenge(identity)

    for attempt in range(mfa.CHALLENGE_MAX_ATTEMPTS):
        with pytest.raises(HTTPException) as error:
            mfa.verify_login_challenge(
                challenge["challenge_token"], "000000"
            )
        assert error.value.status_code == 401

    with pytest.raises(HTTPException):
        mfa.verify_login_challenge(
            challenge["challenge_token"], "000000"
        )

    import hashlib
    import jwt

    payload = jwt.decode(
        challenge["challenge_token"],
        mfa._jwt_secret(),
        algorithms=["HS256"],
    )
    jti_hash = hashlib.sha256(payload["jti"].encode()).hexdigest()

    with mfa.get_connection() as connection:
        row = connection.execute("""
            SELECT jti_hash FROM cp_mfa_challenges
            WHERE jti_hash = ?
        """, (jti_hash,)).fetchone()

    assert row is None
