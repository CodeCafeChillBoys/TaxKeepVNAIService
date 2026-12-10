import base64
import hashlib
import logging
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

logger = logging.getLogger(__name__)

ENCRYPTED_PREFIX = "enc::"
_warned_missing_encryption_key = False


def _build_fernet_key(secret: str) -> bytes:
    """
    Chuyển chuỗi secret thành khóa Fernet hợp lệ (32-byte URL-safe base64).
    - Nếu secret đã là khóa Fernet hợp lệ -> dùng trực tiếp.
    - Nếu là chuỗi mật khẩu bất kỳ -> băm SHA-256 rồi mã hóa URL-safe base64.
    """
    raw_bytes = secret.strip().encode("utf-8")
    try:
        Fernet(raw_bytes)
        return raw_bytes
    except Exception:
        digest = hashlib.sha256(raw_bytes).digest()
        return base64.urlsafe_b64encode(digest)


def get_fernet() -> Fernet:
    """Khởi tạo đối tượng Fernet dùng cho mã hóa/giải mã API Key."""
    global _warned_missing_encryption_key

    secret = settings.API_KEY_ENCRYPTION_KEY
    if secret and secret.strip():
        return Fernet(_build_fernet_key(secret))

    if not _warned_missing_encryption_key:
        logger.warning(
            "API_KEY_ENCRYPTION_KEY chưa được cấu hình trong .env; "
            "đang sử dụng khóa dẫn xuất tạm từ DATABASE_URL. "
            "Hãy thiết lập API_KEY_ENCRYPTION_KEY cố định trong môi trường production."
        )
        _warned_missing_encryption_key = True

    fallback_seed = f"tax-ai-service-api-key-encryption:{settings.DATABASE_URL}"
    return Fernet(_build_fernet_key(fallback_seed))


def is_encrypted_api_key(value: Optional[str]) -> bool:
    """Kiểm tra chuỗi API Key đã được mã hóa hay chưa."""
    return bool(value and value.startswith(ENCRYPTED_PREFIX))


def encrypt_api_key(raw_key: str) -> str:
    """
    Mã hóa API Key bằng Fernet (AES-128-CBC + HMAC-SHA256).
    Mỗi lần gọi sẽ sinh IV ngẫu nhiên mới nên ciphertext luôn khác nhau.
    """
    if not raw_key or not raw_key.strip():
        raise ValueError("API Key không được để trống.")

    clean_key = raw_key.strip()
    if is_encrypted_api_key(clean_key):
        return clean_key

    token = get_fernet().encrypt(clean_key.encode("utf-8")).decode("utf-8")
    return f"{ENCRYPTED_PREFIX}{token}"


def decrypt_api_key(stored_key: Optional[str]) -> str:
    """
    Giải mã API Key lưu trong DB.
    Hỗ trợ tương thích ngược với các key dạng plaintext cũ (chưa có tiền tố 'enc::').
    """
    if not stored_key:
        return ""

    if not is_encrypted_api_key(stored_key):
        return stored_key.strip()

    token = stored_key[len(ENCRYPTED_PREFIX):].encode("utf-8")
    try:
        return get_fernet().decrypt(token).decode("utf-8")
    except InvalidToken as e:
        logger.error("Giải mã API Key thất bại (InvalidToken): %s", e)
        raise ValueError("Không thể giải mã API Key. Vui lòng kiểm tra lại API_KEY_ENCRYPTION_KEY.") from e
