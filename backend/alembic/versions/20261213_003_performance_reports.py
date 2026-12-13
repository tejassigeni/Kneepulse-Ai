"""Add immutable performance_reports table for My Performance snapshots.

Revision ID: d18b42c0f3a9
Revises: 9c4f21e8a712
Create Date: 2026-12-13 12:18:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d18b42c0f3a9"
down_revision: str | None = "9c4f21e8a712"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
    op.create_table(
        "performance_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("report_version", sa.String(length=32), nullable=False),
        sa.Column("scoring_config_version", sa.String(length=64), nullable=False),
        sa.Column("baseline_version", sa.String(length=128), nullable=False),
        sa.Column("target_config_version", sa.String(length=128), nullable=False),
        sa.Column("overall_score", sa.Double(), nullable=True),
        sa.Column("score_category", sa.String(length=64), nullable=False),
        sa.Column("data_quality_status", sa.String(length=32), nullable=False),
        sa.Column("report_snapshot", jsonb_type, nullable=False),
        sa.Column("clinician_notes", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by_physiotherapist_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["rehabilitation_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["reviewed_by_physiotherapist_id"], ["physiotherapists.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "patient_id"],
            ["rehabilitation_sessions.id", "rehabilitation_sessions.patient_id"],
            name="fk_perf_report_session_patient_match",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "data_quality_status IN ('good', 'fair', 'degraded', 'insufficient')",
            name="perf_report_quality_valid",
        ),
        sa.CheckConstraint(
            "review_status IN ('unreviewed', 'reviewed', 'needs_follow_up')",
            name="perf_report_review_status_valid",
        ),
    )
    op.create_index("ix_performance_reports_session_id", "performance_reports", ["session_id"])
    op.create_index("ix_performance_reports_patient_id", "performance_reports", ["patient_id"])
    op.create_index("ix_performance_reports_review_status", "performance_reports", ["review_status"])
    op.create_index("ix_performance_reports_generated_at", "performance_reports", ["generated_at"])
    op.create_index(
        "ix_performance_reports_patient_generated",
        "performance_reports",
        ["patient_id", "generated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_performance_reports_patient_generated", table_name="performance_reports")
    op.drop_index("ix_performance_reports_generated_at", table_name="performance_reports")
    op.drop_index("ix_performance_reports_review_status", table_name="performance_reports")
    op.drop_index("ix_performance_reports_patient_id", table_name="performance_reports")
    op.drop_index("ix_performance_reports_session_id", table_name="performance_reports")
    op.drop_table("performance_reports")
