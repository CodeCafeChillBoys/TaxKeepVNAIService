from contextlib import asynccontextmanager
from typing import Optional
from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import text
import asyncio

from app.core.auth import verify_internal_token
from app.core.config import settings
from app.infrastructure.database import engine
from app.api.routes.tax_rule import tax_rule_routes
from app.api.routes.url_rule import url_rule_routes
from app.api.routes.ocr import dependent_ocr_routes
from app.api.routes.system_config import system_config_routes
from app.api.routes.income_ocr import income_ocr_routes
from app.api.routes.certificate_ocr import certificate_ocr_routes
from app.messaging import start_rabbitmq_consumer, rabbitmq_client
from app.api.routes.tax_rule import tax_chat
from app.api.routes.prompt_template import prompt_template_routes
from app.api.routes.apiKey import ai_key_routes

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Khởi động: kiểm tra kết nối database
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        print(f"[ERROR] Database connection failed on startup: {e}")

    # Khởi động RabbitMQ consumer chạy ngầm
    consumer_task = asyncio.create_task(start_rabbitmq_consumer())

    yield

    # Shutdown logic: Dừng background consumer và đóng kết nối RabbitMQ
    consumer_task.cancel()
    try:
        await consumer_task
    except asyncio.CancelledError:
        pass
    await rabbitmq_client.close()


def create_app(enable_docs: Optional[bool] = None) -> FastAPI:
    docs_enabled = settings.ENABLE_DOCS if enable_docs is None else enable_docs
    application = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Tax AI Service - Bóc tách văn bản pháp luật và RAG hỏi đáp Luật Thuế",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # Chỉ mở CORS cho các origin được cấu hình tường minh (AI Service là dịch vụ nội bộ cho BE gọi)
    allowed_origins = [
        origin.strip()
        for origin in (settings.CORS_ALLOWED_ORIGINS or "").split(",")
        if origin.strip()
    ]
    if allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # Đăng ký các Router - bắt buộc xác thực X-Internal-Token cho toàn bộ route /api/*
    # để chặn truy cập trực tiếp từ bên ngoài hoặc đi qua Gateway catch-all chưa gắn auth
    internal_auth_deps = [Depends(verify_internal_token)]
    application.include_router(tax_rule_routes.router, dependencies=internal_auth_deps)
    application.include_router(url_rule_routes.router, dependencies=internal_auth_deps)
    application.include_router(dependent_ocr_routes.router, dependencies=internal_auth_deps)
    application.include_router(system_config_routes.router, dependencies=internal_auth_deps)
    application.include_router(income_ocr_routes.router, dependencies=internal_auth_deps)
    application.include_router(certificate_ocr_routes.router, dependencies=internal_auth_deps)
    application.include_router(tax_chat.router, dependencies=internal_auth_deps)
    application.include_router(prompt_template_routes.router, dependencies=internal_auth_deps)
    application.include_router(ai_key_routes.router, dependencies=internal_auth_deps)

    @application.get("/", include_in_schema=False)
    def root():
        """Chuyển hướng sang Swagger UI nếu bật docs, ngược lại trả health status"""
        if docs_enabled:
            return RedirectResponse(url="/docs")
        return {"status": "ok", "service": settings.APP_NAME}

    return application


app = create_app()
