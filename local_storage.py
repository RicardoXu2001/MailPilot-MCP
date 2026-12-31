"""Per-user storage on Windows, macOS and Linux. No plaintext fallback."""
import hashlib
import os
from pathlib import Path
import sys
import stat
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken


class Problem(Exception):
    pass


def data_home(platform, user_home, env, override):
    if env.get("MAILPILOT_HOME"):
        home = Path(env["MAILPILOT_HOME"])
    elif override.is_file():
        home = Path(override.read_text(encoding="utf-8-sig").strip())
    elif platform == "darwin":
        home = user_home / "Library" / "Application Support" / "MailPilot"
    elif platform == "win32":
        home = Path(env.get("LOCALAPPDATA") or user_home / "AppData" / "Local") / "MailPilot"
    elif platform == "linux":
        home = user_home / ".local/share/mailpilot"
    else:
        raise Problem("UNSUPPORTED_PLATFORM")
    if not home.is_absolute():
        raise Problem("DATA_DIRECTORY_MUST_BE_ABSOLUTE")
    return home


HOME = data_home(sys.platform, Path.home(), os.environ,
                 Path(__file__).resolve().parent / "configs" / "data-dir.txt")
SUFFIX = ".dpapi" if sys.platform == "win32" else ".enc"
SERVICE = "MailPilot MCP"


def key_id(home):
    return "storage-v1-" + hashlib.sha256(os.fsencode(home.resolve())).hexdigest()


def keychain_cipher(backend, account, create):
    key = backend.get_password(SERVICE, account)
    if key is None:
        if not create:
            raise Problem("KEYCHAIN_KEY_MISSING")
        key = Fernet.generate_key().decode("ascii")
        backend.set_password(SERVICE, account, key)
        if backend.get_password(SERVICE, account) != key:
            raise Problem("KEYCHAIN_WRITE_FAILED")
    return Fernet(key.encode("ascii"))


@lru_cache(maxsize=2)
def mac_cipher(home, create):
    import fcntl
    from keyring.backends.macOS import Keyring
    try:
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Serialize first use across MCP processes; never store a key in the lock file.
        with (home / ".keychain.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            initialized = (home / ".keychain-initialized")
            cipher = keychain_cipher(Keyring(), key_id(home),
                                     create and not initialized.exists() and not any(home.glob("*.enc")))
            initialized.touch(exist_ok=True)
            return cipher
    except Problem:
        raise
    except Exception as exc:
        raise Problem("KEYCHAIN_UNAVAILABLE") from exc


def linux_cipher():
    path = Path(os.environ.get("MAILPILOT_KEY_FILE") or Path.home()/".config/mailpilot/storage.key")
    if not path.is_absolute() or path.resolve().is_relative_to(HOME.resolve()):
        raise Problem("INVALID_KEY_PATH")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                raise Problem("KEY_REQUIRES_PRIVATE_PERMISSIONS")
            return Fernet(stream.read(100).strip())
    except (ValueError, OSError) as exc:
        raise Problem("LINUX_KEY_UNAVAILABLE") from exc


def seal(data):
    if sys.platform == "linux":
        return linux_cipher().encrypt(data)
    if sys.platform == "darwin":
        return mac_cipher(HOME, True).encrypt(data)
    if sys.platform == "win32":
        import win32crypt
        return win32crypt.CryptProtectData(data, "MailPilot", None, None, None, 1)
    raise Problem("UNSUPPORTED_PLATFORM")


def unseal(data):
    if sys.platform == "linux":
        try:
            return linux_cipher().decrypt(data)
        except InvalidToken as exc:
            raise Problem("LINUX_DECRYPT_FAILED") from exc
    if sys.platform == "darwin":
        try:
            return mac_cipher(HOME, False).decrypt(data)
        except InvalidToken as exc:
            raise Problem("KEYCHAIN_DECRYPT_FAILED") from exc
    if sys.platform == "win32":
        import win32crypt
        return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]
    raise Problem("UNSUPPORTED_PLATFORM")
