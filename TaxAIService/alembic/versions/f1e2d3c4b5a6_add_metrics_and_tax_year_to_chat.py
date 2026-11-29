"""add_metrics_and_tax_year_to_chat

Revision ID: f1e2d3c4b5a6
Revises: c8d9e0f1a2b3
Create Date: 2026-11-29 09:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1e2d3c4b5a6'
down_revision: Union[str, Sequence[str], None] = 'c8d9e0f1a2b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Thêm cột tax_year vào chat_sessions
    op.add_column('chat_sessions', sa.Column('tax_year', sa.Integer(), nullable=True))

    # 2. Thêm các cột đánh giá và metrics vào chat_messages
    op.add_column('chat_messages', sa.Column('rating', sa.String(length=20), nullable=True))
    op.add_column('chat_messages', sa.Column('feedback_comment', sa.String(length=500), nullable=True))
    op.add_column('chat_messages', sa.Column('tokens_used', sa.Integer(), nullable=True))
    op.add_column('chat_messages', sa.Column('latency_ms', sa.Integer(), nullable=True))
    op.add_column('chat_messages', sa.Column('model_name', sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column('chat_messages', 'model_name')
    op.drop_column('chat_messages', 'latency_ms')
    op.drop_column('chat_messages', 'tokens_used')
    op.drop_column('chat_messages', 'feedback_comment')
    op.drop_column('chat_messages', 'rating')
    op.drop_column('chat_sessions', 'tax_year')
