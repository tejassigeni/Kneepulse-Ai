"""Add user_accounts, revoked_tokens, exercise_plans, and session plan link.

Revision ID: 9c4f21e8a712
Revises: 86b3ac29f658
Create Date: 2026-12-13 11:55:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c4f21e8a712"
down_revision: str | None = "86b3ac29f658"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=True),
        sa.Column("physiotherapist_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["physiotherapist_id"], ["physiotherapists.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "role IN ('patient', 'physiotherapist', 'admin')",
            name="user_account_role_valid",
        ),
        sa.CheckConstraint(
            "(role = 'patient' AND patient_id IS NOT NULL AND physiotherapist_id IS NULL) OR "
            "(role = 'physiotherapist' AND physiotherapist_id IS NOT NULL AND patient_id IS NULL) OR "
            "(role = 'admin' AND patient_id IS NULL AND physiotherapist_id IS NULL)",
            name="user_account_role_profile_exclusive",
        ),
    )
    op.create_index("ix_user_accounts_email", "user_accounts", ["email"], unique=True)
    op.create_index("ix_user_accounts_role", "user_accounts", ["role"], unique=False)
    op.create_index("ix_user_accounts_patient_id", "user_accounts", ["patient_id"], unique=True)
    op.create_index(
        "ix_user_accounts_physiotherapist_id",
        "user_accounts",
        ["physiotherapist_id"],
        unique=True,
    )

    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("jti"),
    )
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"], unique=False)

    op.create_table(
        "exercise_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("physiotherapist_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("exercise_type", sa.String(length=64), nullable=False),
        sa.Column("affected_limb", sa.String(length=16), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("target_repetitions", sa.Integer(), nullable=False),
        sa.Column("target_rom_deg", sa.Double(), nullable=False),
        sa.Column("target_max_flexion_deg", sa.Double(), nullable=False),
        sa.Column("target_min_extension_deg", sa.Double(), nullable=False),
        sa.Column("target_rep_duration_s", sa.Double(), nullable=False),
        sa.Column("target_sessions_per_week", sa.Integer(), nullable=False),
        sa.Column("clinician_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["physiotherapist_id"], ["physiotherapists.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("affected_limb IN ('left', 'right')", name="plan_limb_valid"),
        sa.CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'archived')",
            name="plan_status_valid",
        ),
        sa.CheckConstraint(
            "target_repetitions > 0 AND target_repetitions <= 200",
            name="plan_target_reps_valid",
        ),
        sa.CheckConstraint(
            "target_rom_deg > 0 AND target_rom_deg <= 160",
            name="plan_target_rom_valid",
        ),
        sa.CheckConstraint(
            "target_max_flexion_deg > 0 AND target_max_flexion_deg <= 160",
            name="plan_target_flexion_valid",
        ),
        sa.CheckConstraint(
            "target_min_extension_deg >= 0 AND target_min_extension_deg <= 120",
            name="plan_target_extension_valid",
        ),
        sa.CheckConstraint(
            "target_rep_duration_s >= 0.5 AND target_rep_duration_s <= 30",
            name="plan_target_duration_valid",
        ),
        sa.CheckConstraint(
            "target_sessions_per_week >= 1 AND target_sessions_per_week <= 21",
            name="plan_target_weekly_valid",
        ),
    )
    op.create_index("ix_exercise_plans_patient_id", "exercise_plans", ["patient_id"], unique=False)
    op.create_index(
        "ix_exercise_plans_physiotherapist_id",
        "exercise_plans",
        ["physiotherapist_id"],
        unique=False,
    )
    op.create_index("ix_exercise_plans_status", "exercise_plans", ["status"], unique=False)

    with op.batch_alter_table("rehabilitation_sessions", schema=None) as batch_op:
        batch_op.add_column(sa.Column("exercise_plan_id", sa.Uuid(), nullable=True))
        batch_op.create_index(
            "ix_rehabilitation_sessions_exercise_plan_id",
            ["exercise_plan_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_rehabilitation_sessions_exercise_plan_id",
            "exercise_plans",
            ["exercise_plan_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("rehabilitation_sessions", schema=None) as batch_op:
        batch_op.drop_constraint("fk_rehabilitation_sessions_exercise_plan_id", type_="foreignkey")
        batch_op.drop_index("ix_rehabilitation_sessions_exercise_plan_id")
        batch_op.drop_column("exercise_plan_id")

    op.drop_index("ix_exercise_plans_status", table_name="exercise_plans")
    op.drop_index("ix_exercise_plans_physiotherapist_id", table_name="exercise_plans")
    op.drop_index("ix_exercise_plans_patient_id", table_name="exercise_plans")
    op.drop_table("exercise_plans")

    op.drop_index("ix_revoked_tokens_expires_at", table_name="revoked_tokens")
    op.drop_table("revoked_tokens")

    op.drop_index("ix_user_accounts_physiotherapist_id", table_name="user_accounts")
    op.drop_index("ix_user_accounts_patient_id", table_name="user_accounts")
    op.drop_index("ix_user_accounts_role", table_name="user_accounts")
    op.drop_index("ix_user_accounts_email", table_name="user_accounts")
    op.drop_table("user_accounts")
