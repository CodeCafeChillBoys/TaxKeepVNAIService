import hmac
from typing import Optional
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

INTERNAL_TOKEN_HEADER = "X-Internal-Token"
_internal_token_header = APIKeyHeader(name=INTERNAL_TOKEN_HEADER, auto_error=False)


def verify_internal_token(
    internal_token: Optional[str] = Security(_internal_token_header),
) -> None:
    """
    Xác thực request nội bộ giữa BE và AI Service bằng shared secret qua header X-Internal-Token.
    Áp dụng nguyên tắc fail-closed: nếu chưa cấu hình INTERNAL_API_SECRET sẽ từ chối mọi request.
    """
    expected_secret = (settings.INTERNAL_API_SECRET or "").strip()
    if not expected_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="INTERNAL_API_SECRET chưa được cấu hình trên AI Service.",
        )

    if not internal_token or not hmac.compare_digest(internal_token.strip(), expected_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Không có quyền truy cập: thiếu hoặc sai X-Internal-Token.",
        )
