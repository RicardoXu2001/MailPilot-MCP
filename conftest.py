"""Keep unit tests independent of the user's login keychain and real mailbox."""
import sys
import pytest
from cryptography.fernet import Fernet
import local_storage
import automation


@pytest.fixture(autouse=True)
def isolated_keychain(request, monkeypatch, tmp_path, tmp_path_factory):
    monkeypatch.setattr(automation, "PENDING", tmp_path / "test-pending")
    if sys.platform == "linux":
        key = tmp_path_factory.mktemp("keys") / "test.key"
        key.write_bytes(Fernet.generate_key())
        key.chmod(0o600)
        monkeypatch.setenv("MAILPILOT_KEY_FILE", str(key))
    if sys.platform == "darwin" and request.node.name != "test_mac_real_keychain":
        cipher = Fernet(Fernet.generate_key())
        monkeypatch.setattr(local_storage, "mac_cipher", lambda home, create: cipher)
