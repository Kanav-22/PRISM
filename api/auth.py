"""
auth.py - lightweight accounts for the multi-bearing feature. Stdlib-only:
pbkdf2_hmac password hashing (per-user salt) + an HMAC-signed bearer token
(user_id + expiry, signed with PRISM_AUTH_SECRET from .env). No new deps, no SDK;
fits the existing psycopg/Store stack.

Auth is ADDITIVE: the lab/watcher path stays anonymous and keeps using config's
bearing. A logged-in user can pick a bearing (catalog or custom) which overrides
config.bearing PER REQUEST only -- physics still reads geometry from a
config-shaped block, so the single-source-of-truth rule holds.

ASCII-only console output.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from config import load_config, resolve_path

_PBKDF2_ROUNDS = 200_000
_TOKEN_TTL_S = 7 * 24 * 3600   # 7 days
_WARNED = False


def _secret() -> bytes:
    global _WARNED
    s = os.environ.get("PRISM_AUTH_SECRET")
    if not s:
        s = os.environ.setdefault("PRISM_AUTH_SECRET", "dev-" + secrets.token_hex(16))
        if not _WARNED:
            print("[auth] WARNING: PRISM_AUTH_SECRET not set; using an ephemeral dev "
                  "secret (tokens invalidate on restart). Set it in .env for real use.")
            _WARNED = True
    return s.encode("utf-8")


# --- password hashing --------------------------------------------------------
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Return (hash_hex, salt_hex) via pbkdf2_hmac(sha256)."""
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                             bytes.fromhex(salt), _PBKDF2_ROUNDS)
    return dk.hex(), salt


def verify_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    calc, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(calc, hash_hex)


# --- token (HMAC-signed; stateless) -----------------------------------------
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue_token(user_id: int, ttl_s: int = _TOKEN_TTL_S) -> str:
    payload = {"uid": int(user_id), "exp": int(time.time()) + int(ttl_s)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + sig


def verify_token(token: str) -> int | None:
    """Return the user_id if the token is valid + unexpired, else None."""
    try:
        body, sig = token.split(".", 1)
        expect = _b64(hmac.new(_secret(), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expect):
            return None
        payload = json.loads(_unb64(body))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return int(payload["uid"])
    except Exception:   # noqa: BLE001 - any malformed token is simply invalid
        return None


# --- bearing catalog ---------------------------------------------------------
_CATALOG: list[dict] | None = None


def bearing_catalog() -> list[dict]:
    """The reference bearing catalog (config/bearings.yaml)."""
    global _CATALOG
    if _CATALOG is None:
        import yaml
        with open(resolve_path("config/bearings.yaml"), "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        _CATALOG = data.get("bearings", [])
    return _CATALOG


# --- geometry override -------------------------------------------------------
def bearing_to_config_block(bearing: dict) -> dict:
    """Normalize a catalog/custom bearing dict into a config.bearing-shaped block.
    Raises ValueError if the required geometry (Nb/Bd/Pd) is missing/invalid."""
    try:
        nb = int(bearing["Nb"]); bd = float(bearing["Bd"]); pd = float(bearing["Pd"])
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"bearing requires numeric Nb, Bd, Pd: {e}") from e
    if nb < 1 or bd <= 0 or pd <= 0 or bd >= pd:
        raise ValueError("bearing geometry out of range (need Nb>=1, 0<Bd<Pd)")
    if "verified" in bearing:
        estimated = not bool(bearing["verified"])
    elif "estimated" in bearing:
        estimated = bool(bearing["estimated"])
    else:
        estimated = True   # custom / unknown provenance
    return {
        "part_number": bearing.get("part") or bearing.get("part_number") or "custom",
        "serial": bearing.get("serial", "unknown"),
        "estimated": estimated,
        "Nb": nb, "Bd": bd, "Pd": pd,
        "theta_deg": float(bearing.get("theta_deg", 0.0)),
        "source": bearing.get("source", "user setup"),
    }


def cfg_with_bearing(bearing: dict | None, base_cfg: dict | None = None) -> dict:
    """Return a config dict with the bearing block overridden from `bearing`.
    A shallow copy with only the top-level 'bearing' key replaced (other nested
    config is shared, never mutated). bearing=None -> the base config unchanged."""
    cfg = base_cfg or load_config()
    if not bearing:
        return cfg
    out = dict(cfg)
    out["bearing"] = bearing_to_config_block(bearing)
    return out


if __name__ == "__main__":
    h, s = hash_password("hunter2")
    print("[auth] pbkdf2 ok:", verify_password("hunter2", h, s),
          "bad:", verify_password("nope", h, s))
    t = issue_token(42)
    print("[auth] token roundtrip uid:", verify_token(t), "tamper:", verify_token(t + "x"))
    print("[auth] catalog entries:", len(bearing_catalog()))
    print("[auth] override:", cfg_with_bearing({"part": "SKF 6205", "Nb": 9, "Bd": 7.94,
          "Pd": 39.04})["bearing"])
