import logging
from typing import Optional, List, Dict
from google import genai
from google.genai import types

from app.core.config import settings
from app.schemas.certificate_ocr.certificate_ocr_schema import (
    GeminiCertificateOcrOutput,
    CertificateOcrResponse,
    CertificateExtractedData
)
from app.prompts.certificate_ocr.certificate_ocr_prompt import build_certificate_ocr_prompt
from app.services.prompt_template.prompt_template_service import PromptTemplateService
from app.services.apiKey.ai_key_manager import AiKeyManager
from app.repositories.interfaces.isystem_config_repository import ISystemConfigRepository

logger = logging.getLogger(__name__)


class CertificateOcrService:
    def __init__(
        self,
        prompt_service: Optional[PromptTemplateService] = None,
        repo: Optional[ISystemConfigRepository] = None,
        db=None
    ):
        self.db = db
        self.repo = repo
        self.client = genai.Client(api_key=settings.GEMINI_API_KEY) if settings.GEMINI_API_KEY else None
        self.model = settings.GEMINI_OCR_MODEL
        self.prompt_service = prompt_service

    def extract_certificate(
        self,
        file_bytes: bytes,
        mime_type: str,
        allowed_types: Optional[List[Dict[str, str]]] = None,
        applied_threshold: Optional[float] = None
    ) -> CertificateOcrResponse:
        """
        Bóc tách thông tin chứng chỉ hành nghề của chuyên gia bằng Gemini Vision Multimodal.
        Tự động phân loại hợp lệ hoặc từ chối nếu không phải chứng chỉ.
        """
        if not file_bytes or len(file_bytes) < 100:
            return CertificateOcrResponse(
                success=False,
                status_code=400,
                message="Tệp tin rỗng hoặc bị lỗi trong quá trình tải lên.",
                errors=[{"code": "ERR_INVALID_FILE", "message": "File bytes empty or too small"}]
            )
        
        try:
            default_prompt = build_certificate_ocr_prompt(allowed_types=allowed_types)
            types_guide = ""
            if allowed_types:
                types_guide = "\nDANH MỤC MÃ LOẠI CHỨNG CHỈ HỢP LỆ ĐƯỢC HỆ THỐNG CHẤP NHẬN:\n"
                for t in allowed_types:
                    code = t.get("code", "")
                    name = t.get("name", "")
                    keywords = t.get("ai_keywords", "")
                    types_guide += f"- Mã: `{code}` | Tên: {name} | Dấu hiệu nhận biết: [{keywords}]\n"
                types_guide += "- Mã: `OTHER` | Dành cho các chứng chỉ hoặc bằng cấp chuyên môn hợp lệ khác nhưng không thuộc các mã trên.\n"

            if self.prompt_service:
                system_instruction = self.prompt_service.get_rendered_prompt(
                    prompt_key="PROMPT_CERTIFICATE_OCR",
                    default_template=default_prompt,
                    params={"allowed_types_guide": types_guide}
                )
            else:
                system_instruction = default_prompt
            contents = [
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type)

            ]

            def _call_gemini(client, model):
                return client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        http_options=types.HttpOptions(api_version="v1beta"),
                        system_instruction=system_instruction,
                        response_mime_type="application/json",
                        response_schema=GeminiCertificateOcrOutput,
                        temperature=0.0  # Loại trừ ảo giác
                    )
                )

            db_session = getattr(self, "db", None)
            response = AiKeyManager.execute_with_failover(
                db_session, _call_gemini, default_client=self.client, model=self.model
            )

            raw_json = (response.text or "").strip()
            if not raw_json:
                return CertificateOcrResponse(
                    success=False,
                    status_code=422,
                    message="AI không thể đọc được nội dung từ tài liệu. Ảnh có thể bị nhòe hoặc quá mờ.",
                    errors=[{"code": "ERR_UNREADABLE", "message": "Empty model output"}]
                )

            doc: GeminiCertificateOcrOutput = GeminiCertificateOcrOutput.model_validate_json(raw_json)

            # Trường hợp 1: AI xác định hình ảnh KHÔNG PHẢI CHỨNG CHỈ HỢP LỆ
            if not doc.is_certificate:
                rejection_msg = doc.rejection_reason or "Hình ảnh tải lên không phải là chứng chỉ hoặc bằng cấp chuyên môn hợp lệ."
                return CertificateOcrResponse(
                    success=False,
                    status_code=400,
                    message=rejection_msg,
                    errors=[{
                        "code": "ERR_NOT_A_CERTIFICATE",
                        "field": "file",
                        "message": rejection_msg
                    }]
                )

            # Trường hợp 2: Thiếu trường bắt buộc họ tên trên chứng chỉ
            if not doc.full_name or len(doc.full_name.strip()) < 2:
                return CertificateOcrResponse(
                    success=False,
                    status_code=422,
                    message="Không thể nhận diện được họ và tên người được cấp trên chứng chỉ. Vui lòng chụp rõ nét hơn.",
                    errors=[{
                        "code": "ERR_MISSING_NAME",
                        "field": "fullName",
                        "message": "Không tìm thấy họ tên trên chứng chỉ"
                    }]
                )

            # Tính độ tin cậy trung bình
            if doc.fields:
                scores = [f.confidence_score for f in doc.fields]
                overall_conf = round(sum(scores) / len(scores), 2)
            else:
                overall_conf = 0.92

            if applied_threshold is None or applied_threshold <= 0:
                cert_type = getattr(doc, "certificate_type", None) or "EXPERT_CERTIFICATE"
                if self.repo:
                    threshold_val = self.repo.get_system_threshold(category_code=cert_type, default=0.80)
                else:
                    threshold_val = 0.80
            else:
                threshold_val = applied_threshold

            is_passed_threshold = overall_conf >= threshold_val

            # Kiểm tra xem mã loại chứng chỉ nhận diện được có nằm trong danh mục hệ thống cho phép không
            valid_codes = [t.get("code") for t in (allowed_types or []) if t.get("code")]
            if valid_codes:
                is_valid_type = doc.detected_type in valid_codes
            else:
                is_valid_type = doc.detected_type in {"TAX_AGENT", "CPA", "ACCOUNTANT", "CHIEF_ACCOUNTANT"}

            extracted_data = CertificateExtractedData(
                detected_type=doc.detected_type,
                is_valid_type=is_valid_type,
                certificate_name=doc.certificate_name,
                certificate_number=doc.certificate_number,
                full_name=doc.full_name.strip().upper() if doc.full_name else None,
                citizen_id=doc.citizen_id.strip() if doc.citizen_id else None,
                date_of_birth=doc.date_of_birth,
                issuing_authority=doc.issuing_authority,
                issue_date=doc.issue_date,
                has_expiry=doc.has_expiry,
                expiry_date=doc.expiry_date,
                overall_confidence=overall_conf,
                applied_threshold=threshold_val,
                is_passed_threshold=is_passed_threshold
            )

            return CertificateOcrResponse(
                success=True,
                status_code=200,
                message="Bóc tách chứng chỉ hành nghề thành công.",
                overall_confidence=overall_conf,
                applied_threshold=threshold_val,
                is_passed_threshold=is_passed_threshold,
                data=extracted_data
            )

        except Exception as e:
            logger.error(f"Lỗi ngoại lệ khi gọi OCR chứng chỉ: {str(e)}", exc_info=True)
            return CertificateOcrResponse(
                success=False,
                status_code=500,
                message=f"Lỗi trong quá trình AI phân tích tài liệu: {str(e)}",
                errors=[{"code": "ERR_INTERNAL_AI", "message": str(e)}]
            )