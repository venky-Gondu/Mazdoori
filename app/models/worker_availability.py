from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import Column, Date, ForeignKey, UniqueConstraint, DDL, event
from uuid import uuid4
from app.core.db_config import Base


class WorkerAvailability(Base):
    __tablename__ = "worker_availability"
    __table_args__ = (
        UniqueConstraint("worker_id", "job_id", name="uq_worker_job_availability"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    worker_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    job_id = Column(UUID(as_uuid=True), ForeignKey("jobs.id"), nullable=False, index=True)


# Enforce non-overlapping worker bookings at the database level in PostgreSQL.
_add_exclusion_ddl = DDL(
    "CREATE EXTENSION IF NOT EXISTS btree_gist; "
    "ALTER TABLE worker_availability "
    "ADD CONSTRAINT excl_worker_availability_no_overlap "
    "EXCLUDE USING gist (worker_id WITH =, daterange(start_date, end_date, '[]') WITH &&);"
).execute_if(dialect="postgresql")

event.listen(WorkerAvailability.__table__, "after_create", _add_exclusion_ddl)
