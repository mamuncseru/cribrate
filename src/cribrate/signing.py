"""SSH signatures (the SSHSIG format of `ssh-keygen -Y sign`) in pure Python.

Signing and verification use the `cryptography` package, so neither needs
a particular OpenSSH version.  Ed25519 and RSA keys are supported.  Keys
held only by an agent or a hardware token are not supported yet: for those
the signature has to be produced by `ssh-keygen -Y sign -n cribrate-record-v1`
and is verified here all the same (Ed25519 and RSA only).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

NAMESPACE = b"cribrate-record-v1"      # a signature made for anything else cannot be replayed here
MAGIC = b"SSHSIG"
IDENTITY = Path(os.environ.get("CRIBRATE_HOME", Path.home() / ".config" / "cribrate")) / "identity.json"


class SigningError(Exception):
    pass


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
    except ImportError:
        raise SigningError("signatures need the `cryptography` package: pip install 'cribrate[sign]'") from None
    return hashes, serialization, ed25519, padding, rsa


def _s(b: bytes) -> bytes:
    return struct.pack(">I", len(b)) + b


def _read(buf: bytes, pos: int) -> tuple[bytes, int]:
    (n,) = struct.unpack(">I", buf[pos:pos + 4])
    if pos + 4 + n > len(buf):
        raise SigningError("malformed signature")
    return buf[pos + 4:pos + 4 + n], pos + 4 + n


def _to_sign(message: bytes) -> bytes:
    return MAGIC + _s(NAMESPACE) + _s(b"") + _s(b"sha512") + _s(hashlib.sha512(message).digest())


def fingerprint(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def key_type(blob: bytes) -> str:
    return _read(blob, 0)[0].decode()


def public_blob(public_line: str) -> bytes:
    parts = public_line.split()
    for i, p in enumerate(parts):
        if p.startswith(("ssh-", "ecdsa-", "sk-")) and i + 1 < len(parts):
            return base64.b64decode(parts[i + 1])
    raise SigningError("not an SSH public key line")


def _private(key_path: Path, passphrase: bytes | None = None):
    hashes, serialization, ed25519, padding, rsa = _crypto()
    try:
        data = Path(key_path).expanduser().read_bytes()
    except OSError as e:
        raise SigningError(f"cannot read the key {key_path}: {e.strerror}") from None
    try:
        return serialization.load_ssh_private_key(data, passphrase)
    except (ValueError, TypeError) as e:
        if passphrase is None and sys.stdin.isatty() and ("password" in str(e).lower() or "encrypted" in str(e).lower()):
            import getpass
            return _private(key_path, getpass.getpass(f"Passphrase for {key_path}: ").encode())
        raise SigningError(f"cannot load the key {key_path}: {e}") from None
    except Exception as e:                                  # unsupported key types raise their own errors
        raise SigningError(f"cannot load the key {key_path}: {e}") from None


def public_line(key_path: Path) -> str:
    """`keytype base64` for a private key, from the .pub file beside it when there is one."""
    pub = Path(str(Path(key_path).expanduser()) + ".pub")
    if pub.exists():
        return " ".join(pub.read_text(encoding="utf-8").split()[:2])
    _, serialization, *_ = _crypto()
    return _private(key_path).public_key().public_bytes(serialization.Encoding.OpenSSH,
                                                         serialization.PublicFormat.OpenSSH).decode()


def sign(message: bytes, key_path: Path, passphrase: bytes | None = None) -> str:
    """An armored SSHSIG signature of `message` with the private key at `key_path`."""
    hashes, serialization, ed25519, padding, rsa = _crypto()
    key = _private(key_path, passphrase)
    pub = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    blob = base64.b64decode(pub.split()[1])
    data = _to_sign(message)
    if isinstance(key, ed25519.Ed25519PrivateKey):
        sig = _s(b"ssh-ed25519") + _s(key.sign(data))
    elif isinstance(key, rsa.RSAPrivateKey):
        sig = _s(b"rsa-sha2-512") + _s(key.sign(data, padding.PKCS1v15(), hashes.SHA512()))
    else:
        raise SigningError("only Ed25519 and RSA keys are supported")
    raw = MAGIC + struct.pack(">I", 1) + _s(blob) + _s(NAMESPACE) + _s(b"") + _s(b"sha512") + _s(sig)
    b64 = base64.b64encode(raw).decode()
    return "\n".join(["-----BEGIN SSH SIGNATURE-----", *[b64[i:i + 70] for i in range(0, len(b64), 70)],
                      "-----END SSH SIGNATURE-----"])


def verify(message: bytes, armored: str) -> bytes:
    """The public key blob that made this signature over `message`.
    Raises SigningError if the signature is not valid."""
    hashes, serialization, ed25519, padding, rsa = _crypto()
    from cryptography.exceptions import InvalidSignature
    try:
        raw = base64.b64decode("".join(l for l in armored.strip().splitlines() if not l.startswith("-----")))
        if raw[:6] != MAGIC or struct.unpack(">I", raw[6:10])[0] != 1:
            raise SigningError("not an SSH signature")
        blob, pos = _read(raw, 10)
        namespace, pos = _read(raw, pos)
        _, pos = _read(raw, pos)
        hash_alg, pos = _read(raw, pos)
        sig, pos = _read(raw, pos)
        algo, p2 = _read(sig, 0)
        sig_raw, _ = _read(sig, p2)
    except (ValueError, struct.error):
        raise SigningError("malformed signature") from None
    if namespace != NAMESPACE:
        raise SigningError("the signature was made for something else (wrong namespace)")
    if hash_alg != b"sha512":
        raise SigningError("unsupported hash in signature")
    data = _to_sign(message)
    kt = key_type(blob)
    try:
        pub = serialization.load_ssh_public_key(kt.encode() + b" " + base64.b64encode(blob))
        if kt == "ssh-ed25519" and algo == b"ssh-ed25519":
            pub.verify(sig_raw, data)
        elif kt == "ssh-rsa" and algo in (b"rsa-sha2-512", b"rsa-sha2-256"):
            pub.verify(sig_raw, data, padding.PKCS1v15(),
                       hashes.SHA512() if algo == b"rsa-sha2-512" else hashes.SHA256())
        else:
            raise SigningError(f"cannot verify a {kt} signature yet")
    except InvalidSignature:
        raise SigningError("the signature does not match the content") from None
    except ValueError as e:
        raise SigningError(f"bad public key in signature: {e}") from None
    return blob


def load_signers(text: str) -> dict[str, dict]:
    """An allowed-signers file: one `name keytype base64 [comment]` per line
    (options before the key type are ignored).  Returns fingerprint -> {name, type}."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            blob = public_blob(line)
        except (SigningError, ValueError):
            raise SigningError(f"signers file: cannot read the line starting `{line[:30]}`") from None
        out[fingerprint(blob)] = dict(name=line.split()[0], type=key_type(blob))
    return out


def identity() -> dict:
    """{name, key} of the person at this machine, or {}."""
    out = json.loads(IDENTITY.read_text(encoding="utf-8")) if IDENTITY.exists() else {}
    if os.environ.get("CRIBRATE_KEY"):
        out["key"] = os.environ["CRIBRATE_KEY"]
    if os.environ.get("CRIBRATE_NAME"):
        out["name"] = os.environ["CRIBRATE_NAME"]
    return out


def save_identity(name: str, key: str | None) -> None:
    """Remember the name (and private key path) of the person at this machine."""
    from .store import write_atomic
    write_atomic(IDENTITY, json.dumps(dict(name=name, **({"key": str(Path(key).expanduser())} if key else {})),
                                      indent=1, ensure_ascii=False))
