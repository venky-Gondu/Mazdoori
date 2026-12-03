"""Add otp_records, job end_date/indexes, and DB booking constraints

Revision ID: security_and_constraints_001
Revises: make_location_required
Create Date: 2026-11-25

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "security_and_constraints_001"
down_revision: Union[str, Sequence[str], None] = "make_location_required"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "otp_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("otp_hash", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("send_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_otp_records_phone", "otp_records", ["phone"], unique=True)

    op.add_column("jobs", sa.Column("end_date", sa.Date(), nullable=True))
    op.execute(
        "UPDATE jobs SET end_date = start_date + ((duration_days - 1) * INTERVAL '1 day') "
        "WHERE end_date IS NULL"
    )
    op.create_index("ix_jobs_end_date", "jobs", ["end_date"])
    op.create_index("ix_jobs_start_date", "jobs", ["start_date"])
    op.create_index("ix_jobs_farmer_id", "jobs", ["farmer_id"])
    op.create_index("ix_jobs_lat_lon", "jobs", ["latitude", "longitude"])

    op.alter_column("job_applications", "job_id", existing_type=sa.UUID(), nullable=False)
    op.alter_column("job_applications", "worker_id", existing_type=sa.UUID(), nullable=False)
    op.create_unique_constraint(
        "uq_job_worker_application", "job_applications", ["job_id", "worker_id"]
    )
    op.create_index("ix_job_applications_job_id", "job_applications", ["job_id"])
    op.create_index("ix_job_applications_worker_id", "job_applications", ["worker_id"])

    op.alter_column("worker_availability", "worker_id", existing_type=sa.UUID(), nullable=False)
    op.alter_column("worker_availability", "start_date", existing_type=sa.Date(), nullable=False)
    op.alter_column("worker_availability", "end_date", existing_type=sa.Date(), nullable=False)
    op.alter_column("worker_availability", "job_id", existing_type=sa.UUID(), nullable=False)
    op.create_unique_constraint(
        "uq_worker_job_availability", "worker_availability", ["worker_id", "job_id"]
    )
    op.create_index("ix_worker_availability_worker_id", "worker_availability", ["worker_id"])
    op.create_index("ix_worker_availability_job_id", "worker_availability", ["job_id"])

    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")
    op.execute(
        "ALTER TABLE worker_availability "
        "ADD CONSTRAINT excl_worker_availability_no_overlap "
        "EXCLUDE USING gist (worker_id WITH =, daterange(start_date, end_date, '[]') WITH &&);"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE worker_availability DROP CONSTRAINT IF EXISTS excl_worker_availability_no_overlap;"
    )
    op.drop_index("ix_worker_availability_job_id", table_name="worker_availability")
    op.drop_index("ix_worker_availability_worker_id", table_name="worker_availability")
    op.drop_constraint("uq_worker_job_availability", "worker_availability", type_="unique")
    op.alter_column("worker_availability", "job_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("worker_availability", "end_date", existing_type=sa.Date(), nullable=True)
    op.alter_column("worker_availability", "start_date", existing_type=sa.Date(), nullable=True)
    op.alter_column("worker_availability", "worker_id", existing_type=sa.UUID(), nullable=True)

    op.drop_index("ix_job_applications_worker_id", table_name="job_applications")
    op.drop_index("ix_job_applications_job_id", table_name="job_applications")
    op.drop_constraint("uq_job_worker_application", "job_applications", type_="unique")
    op.alter_column("job_applications", "worker_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("job_applications", "job_id", existing_type=sa.UUID(), nullable=True)

    op.drop_index("ix_jobs_lat_lon", table_name="jobs")
    op.drop_index("ix_jobs_farmer_id", table_name="jobs")
    op.drop_index("ix_jobs_start_date", table_name="jobs")
    op.drop_index("ix_jobs_end_date", table_name="jobs")
    op.drop_column("jobs", "end_date")

    op.drop_index("ix_otp_records_phone", table_name="otp_records")
    op.drop_table("otp_records")
