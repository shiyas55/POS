"""Encrypted Ed25519 developer signing vault for AL License Manager."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from typing import Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

KDF_ITERATIONS = 600_000
VAULT_VERSION = 1


class VaultError(Exception):
    """Raised on vault creation, unlocking, or validation errors."""


def normalize_machine_id(raw_id: str) -> str:
    """Normalize a machine fingerprint to uppercase hexadecimal characters without hyphens."""
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", (raw_id or "").strip()).upper()
    if len(cleaned) != 24:
        raise VaultError("Machine fingerprint must contain 24 hexadecimal characters (e.g. 4B57-DBE9-D4B7-9D17-CF90-116F).")
    return cleaned


def format_machine_id(normalized: str) -> str:
    """Format a 24-character hex fingerprint in 4-character hyphenated groups."""
    clean = normalize_machine_id(normalized)
    return "-".join(clean[i : i + 4] for i in range(0, len(clean), 4))


def _derive_kek(passphrase: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> bytes:
    if not passphrase or len(passphrase) < 8:
        raise VaultError("Vault passphrase must be at least 8 characters long.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(payload, indent=2).encode("utf-8")
    tmp_path.write_bytes(raw)
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def create_vault(vault_path: Path, passphrase: str, *, overwrite: bool = False) -> str:
    """Generate a new Ed25519 keypair, encrypt the private key at rest, and return the public PEM."""
    vault_path = Path(vault_path)
    if vault_path.exists() and not overwrite:
        raise VaultError(f"Signing vault already exists at {vault_path}")

    private_key = Ed25519PrivateKey.generate()
    private_seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")

    salt = os.urandom(16)
    nonce = os.urandom(12)
    kek = _derive_kek(passphrase, salt, KDF_ITERATIONS)
    aad = b"AL-LICENSE-VAULT-V1"
    ciphertext = AESGCM(kek).encrypt(nonce, private_seed, aad)

    blob = {
        "version": VAULT_VERSION,
        "algorithm": "Ed25519",
        "kdf": "pbkdf2-hmac-sha256",
        "iterations": KDF_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "public_key_pem": public_pem,
    }
    _atomic_write_json(vault_path, blob)
    return public_pem


def read_public_key_pem(vault_path: Path) -> str:
    """Read the Ed25519 public verification PEM from a developer vault without unlocking."""
    vault_path = Path(vault_path)
    if not vault_path.exists():
        raise VaultError(f"Signing vault not found at {vault_path}")
    blob = json.loads(vault_path.read_text(encoding="utf-8"))
    pem = blob.get("public_key_pem", "")
    if "BEGIN PUBLIC KEY" not in pem:
        raise VaultError("Vault does not contain a valid Ed25519 public key.")
    return pem


def unlock_private_key(vault_path: Path, passphrase: str) -> Tuple[Ed25519PrivateKey, str]:
    """Decrypt and return the Ed25519PrivateKey and its public PEM using the developer passphrase."""
    vault_path = Path(vault_path)
    if not vault_path.exists():
        raise VaultError(f"Signing vault not found at {vault_path}")
    try:
        blob = json.loads(vault_path.read_text(encoding="utf-8"))
        salt = base64.b64decode(blob["salt"])
        nonce = base64.b64decode(blob["nonce"])
        ciphertext = base64.b64decode(blob["ciphertext"])
        iterations = int(blob.get("iterations", KDF_ITERATIONS))
    except Exception as exc:
        raise VaultError("Signing vault file is corrupted.") from exc

    kek = _derive_kek(passphrase, salt, iterations)
    try:
        seed = AESGCM(kek).decrypt(nonce, ciphertext, b"AL-LICENSE-VAULT-V1")
    except InvalidTag as exc:
        raise VaultError("Incorrect vault passphrase or tampered vault file.") from exc

    private_key = Ed25519PrivateKey.from_private_bytes(seed)
    return private_key, blob["public_key_pem"]


def rotate_passphrase(vault_path: Path, current_passphrase: str, new_passphrase: str) -> None:
    """Re-encrypt the stored Ed25519 private key under a fresh salt, nonce, and passphrase."""
    private_key, public_pem = unlock_private_key(vault_path, current_passphrase)
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    salt = os.urandom(16)
    nonce = os.urandom(12)
    kek = _derive_kek(new_passphrase, salt, KDF_ITERATIONS)
    ciphertext = AESGCM(kek).encrypt(nonce, seed, b"AL-LICENSE-VAULT-V1")
    blob = {
        "version": VAULT_VERSION,
        "algorithm": "Ed25519",
        "kdf": "pbkdf2-hmac-sha256",
        "iterations": KDF_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        "public_key_pem": public_pem,
    }
    _atomic_write_json(Path(vault_path), blob)


def export_public_key(vault_path: Path, destination_pem: Path) -> Path:
    """Write the public verification key PEM to destination_pem for embedding in AL POS ERP."""
    pem = read_public_key_pem(vault_path)
    dest = Path(destination_pem)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(pem, encoding="utf-8")
    return dest
