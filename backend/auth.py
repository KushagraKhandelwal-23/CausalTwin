"""Lightweight local authentication and signed-cookie session manager."""
import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

from .plant import DATA

USERS_FILE = DATA / "users.json"
SESSION_COOKIE = "causaltwin_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 hours
SECRET_FILE = DATA / ".session_secret"

_MEM_SECRET: bytes | None = None
_MEM_USERS: dict[str, dict] | None = None


def _default_users() -> dict[str, dict]:
    salt, digest = _hash_password("demo1234")
    return {
        "operator@causaltwin.local": {
            "email": "operator@causaltwin.local",
            "name": "Maya Lin",
            "role": "Line Lead (Demo)",
            "salt": salt,
            "password_hash": digest,
        }
    }


def _safe_write_text(path: Path, content: str) -> None:
    """Write atomically when disk space allows; never leave a 0-byte truncated file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        DATA.mkdir(exist_ok=True)
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _get_secret() -> bytes:
    global _MEM_SECRET
    if _MEM_SECRET is not None:
        return _MEM_SECRET
    if SECRET_FILE.exists():
        try:
            raw = SECRET_FILE.read_text(encoding="utf-8").strip()
            if raw:
                _MEM_SECRET = raw.encode("utf-8")
                return _MEM_SECRET
        except OSError:
            pass
    secret = secrets.token_hex(32)
    _MEM_SECRET = secret.encode("utf-8")
    _safe_write_text(SECRET_FILE, secret)
    return _MEM_SECRET


def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return salt.hex(), digest.hex()


def _load_users() -> dict[str, dict]:
    global _MEM_USERS
    if _MEM_USERS is not None:
        return _MEM_USERS
    if USERS_FILE.exists():
        try:
            raw = USERS_FILE.read_text(encoding="utf-8").strip()
            if raw:
                loaded = json.loads(raw)
                if isinstance(loaded, dict) and loaded:
                    _MEM_USERS = loaded
                    return _MEM_USERS
        except (OSError, json.JSONDecodeError):
            pass
    _MEM_USERS = _default_users()
    _safe_write_text(USERS_FILE, json.dumps(_MEM_USERS, indent=2))
    return _MEM_USERS


def _save_users(users: dict[str, dict]) -> None:
    global _MEM_USERS
    _MEM_USERS = users
    _safe_write_text(USERS_FILE, json.dumps(users, indent=2))


SOCIAL_PROVIDERS = {
    "google": "Google",
    "facebook": "Facebook",
    "linkedin": "LinkedIn",
}


def public_user(record: dict) -> dict:
    return {
        "email": record["email"],
        "name": record["name"],
        "role": record["role"],
        "provider": record.get("provider", "local"),
    }


def authenticate(email: str, password: str) -> dict | None:
    users = _load_users()
    record = users.get(email.strip().lower())
    if not record:
        return None
    _, candidate = _hash_password(password, record["salt"])
    if hmac.compare_digest(candidate, record["password_hash"]):
        return public_user(record)
    return None


def register_user(name: str, email: str, password: str, role: str = "Operations Engineer") -> dict:
    clean_email = email.strip().lower()
    users = _load_users()
    if clean_email in users:
        raise ValueError("An account with this email already exists.")
    salt, digest = _hash_password(password)
    record = {
        "email": clean_email,
        "name": name.strip(),
        "role": role.strip() or "Operations Engineer",
        "salt": salt,
        "password_hash": digest,
    }
    users[clean_email] = record
    _save_users(users)
    return public_user(record)


def demo_user() -> dict:
    users = _load_users()
    record = users.get("operator@causaltwin.local")
    if record:
        return public_user(record)
    return {"email": "operator@causaltwin.local", "name": "Maya Lin", "role": "Line Lead (Demo)", "provider": "demo"}


def social_authenticate(provider: str, email: str, name: str) -> dict:
    """Create or sign in a local operator account linked to a simulated SSO provider."""
    key = provider.strip().lower()
    if key not in SOCIAL_PROVIDERS:
        raise ValueError(f"Unsupported SSO provider: {provider}")
    clean_email = email.strip().lower()
    clean_name = name.strip() or clean_email.split("@")[0].replace(".", " ").title()
    provider_label = SOCIAL_PROVIDERS[key]
    users = _load_users()
    existing = users.get(clean_email)
    if existing:
        existing["name"] = clean_name
        existing["provider"] = key
        if existing.get("role", "").startswith("Operations"):
            existing["role"] = f"{provider_label} SSO"
        record = existing
    else:
        salt, digest = _hash_password(secrets.token_hex(16))
        record = {
            "email": clean_email,
            "name": clean_name,
            "role": f"{provider_label} SSO",
            "provider": key,
            "salt": salt,
            "password_hash": digest,
        }
    users[clean_email] = record
    _save_users(users)
    return public_user(record)


def sign_session(user: dict) -> str:
    payload = {"user": user, "exp": int(time.time()) + SESSION_TTL_SECONDS}
    body = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(_get_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_session(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    expected = hmac.new(_get_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload.get("user")
    except Exception:
        return None
