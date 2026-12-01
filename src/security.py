"""Encrypts Gmail tokens before they are stored in the database."""
from cryptography.fernet import Fernet, InvalidToken

from . import config


def _load_key():
    key = config.get_setting("ENCRYPTION_KEY")
    if key:
        return key.encode()
    # Local development: create a key file once (git-ignored). On the cloud, set ENCRYPTION_KEY.
    if config.LOCAL_KEY_FILE.exists():
        return config.LOCAL_KEY_FILE.read_bytes().strip()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    config.LOCAL_KEY_FILE.write_bytes(key)
    return key


_fernet = Fernet(_load_key())


def encrypt(text: str) -> str:
    return _fernet.encrypt(text.encode()).decode()


def decrypt(token: str):
    """Return the decrypted text, or None if it cannot be decrypted (e.g. the key changed)."""
    try:
        return _fernet.decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def local_key_text():
    """The key currently in use, for exporting to Streamlit Cloud secrets."""
    return _load_key().decode()
