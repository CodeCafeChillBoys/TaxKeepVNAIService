from app.core import exclude_from_coverage
import uuid
from typing import List, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.chat_session import ChatSession
from app.models.chat_message import ChatMessage


@exclude_from_coverage
class ChatHistoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_session(self, session_id: uuid.UUID) -> Optional[ChatSession]:
        """Lấy thông tin của một phiên trò chuyện theo ID."""
        return self.db.query(ChatSession).filter(ChatSession.id == session_id).first()

    def get_or_create_session(
        self, 
        session_id: Optional[uuid.UUID] = None, 
        first_question: str = "", 
        user_id: Optional[uuid.UUID] = None,
        tax_year: Optional[int] = None
    ) -> ChatSession:
        """Nếu truyền session_id thì tìm trong DB; nếu không thì tạo phiên mới."""
        if session_id:
            session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
            if session:
                updated = False
                # Cập nhật user_id nếu trước đó chưa có mà bây giờ được cung cấp
                if user_id and not session.user_id:
                    session.user_id = user_id
                    updated = True
                # Cập nhật tax_year nếu trước đó chưa có mà bây giờ được cung cấp
                if tax_year and not session.tax_year:
                    session.tax_year = tax_year
                    updated = True
                if updated:
                    self.db.commit()
                return session

        # Tự sinh tiêu đề ngắn từ câu hỏi đầu tiên
        title = (first_question[:50] + "...") if len(first_question) > 50 else (first_question or "Cuộc trò chuyện mới")
        new_session = ChatSession(
            id=session_id or uuid.uuid4(), 
            user_id=user_id, 
            title=title,
            tax_year=tax_year
        )
        self.db.add(new_session)
        self.db.commit()
        self.db.refresh(new_session)
        return new_session

    def save_message(
        self, 
        session_id: uuid.UUID, 
        role: str, 
        content: str,
        tokens_used: Optional[int] = None,
        latency_ms: Optional[int] = None,
        model_name: Optional[str] = None
    ) -> ChatMessage:
        """Lưu một tin nhắn mới (user hoặc assistant) cùng các metrics (token, latency) vào DB."""
        message = ChatMessage(
            id=uuid.uuid4(),
            session_id=session_id,
            role=role,
            content=content,
            tokens_used=tokens_used,
            latency_ms=latency_ms,
            model_name=model_name
        )
        self.db.add(message)

        # Cập nhật updated_at cho session
        session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session:
            session.updated_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(message)
        return message

    def save_feedback(
        self,
        message_id: uuid.UUID,
        rating: str,
        feedback_comment: Optional[str] = None
    ) -> Optional[ChatMessage]:
        """Lưu đánh giá hữu ích (like/dislike) và góp ý của người dùng vào tin nhắn."""
        message = self.db.query(ChatMessage).filter(ChatMessage.id == message_id).first()
        if message:
            message.rating = rating
            message.feedback_comment = feedback_comment
            self.db.commit()
            self.db.refresh(message)
        return message

    def get_recent_messages(self, session_id: uuid.UUID, limit: int = 6) -> List[ChatMessage]:
        """
        Lấy tối đa N tin nhắn gần nhất của phiên này để làm ngữ cảnh.
        Sắp xếp tăng dần theo thời gian để gửi cho AI đọc theo đúng trình tự.
        Đảm bảo lọc bỏ các tin nhắn trùng vai trò liên tiếp (nếu có lỗi trước đó)
        để không vi phạm quy tắc bắt buộc luân phiên vai trò của Gemini API.
        """
        messages = (
            self.db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
            .all()
        )
        messages.reverse()

        # Sanitize alternating roles
        sanitized: List[ChatMessage] = []
        for msg in messages:
            if not sanitized:
                sanitized.append(msg)
            else:
                # Nếu cùng role với tin nhắn trước đó, chỉ giữ tin nhắn sau cùng
                if sanitized[-1].role == msg.role:
                    sanitized[-1] = msg
                else:
                    sanitized.append(msg)

        return sanitized

    def get_user_sessions(
        self, 
        user_id: Optional[uuid.UUID] = None, 
        limit: int = 50, 
        skip: int = 0
    ) -> List[ChatSession]:
        """Lấy danh sách các phiên chat của user (sắp xếp mới nhất lên đầu), hỗ trợ phân trang."""
        if not user_id:
            return []
        query = self.db.query(ChatSession).filter(ChatSession.user_id == user_id)
        return query.order_by(ChatSession.updated_at.desc()).offset(skip).limit(limit).all()

    def update_session_title(self, session_id: uuid.UUID, title: str) -> Optional[ChatSession]:
        """Cập nhật tiêu đề phiên trò chuyện."""
        session = self.get_session(session_id)
        if session:
            session.title = title.strip()
            session.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(session)
        return session

    def get_session_messages(self, session_id: uuid.UUID) -> List[ChatMessage]:
        """Lấy toàn bộ tin nhắn trong một phiên trò chuyện theo thứ tự thời gian."""
        return (
            self.db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )

    def delete_session(self, session_id: uuid.UUID) -> bool:
        """Xóa một phiên trò chuyện cùng toàn bộ tin nhắn thuộc phiên đó."""
        session = self.db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session:
            self.db.delete(session)
            self.db.commit()
            return True
        return False
