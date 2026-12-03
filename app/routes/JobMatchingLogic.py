import math
from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db_config import get_db
from app.core.security import get_current_user
from app.models.job_applications import ApplicationStatus, JobApplication
from app.models.jobs import Job
from app.models.user import User
from app.routes.Worker_availabilty_updation import (
    check_worker_availability,
    worker_availabilty_updation,
)
from app.schemas.job import JobSchema

router = APIRouter(prefix="/Finding", tags=["FindingJobs"])

SEARCH_RADIUS_KM = 5.0


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def compute_bounding_box(lat: float, lon: float, radius_km: float = SEARCH_RADIUS_KM):
    """Return (min_lat, max_lat, min_lon, max_lon) bounding box for SQL pre-filtering."""
    lat_delta = radius_km / 111.045
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    lon_delta = radius_km / (111.045 * cos_lat)
    return (lat - lat_delta, lat + lat_delta, lon - lon_delta, lon + lon_delta)


def _job_end_date(job: Job) -> date:
    if job.end_date is not None:
        return job.end_date
    return job.start_date + timedelta(days=job.duration_days - 1)


@router.get("/jobs/{worker_id}")
def find_jobs(
    worker_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Find nearby, non-expired, non-full jobs for a worker using a SQL bounding-box filter."""
    if current_user.id != worker_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access these jobs",
        )
    if current_user.role.value != "WORKER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workers can browse jobs",
        )

    worker = current_user
    if worker.latitude is None or worker.longitude is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Location not available. Please enable location.",
        )

    today = date.today()
    min_lat, max_lat, min_lon, max_lon = compute_bounding_box(
        worker.latitude, worker.longitude, SEARCH_RADIUS_KM
    )

    approved_subq = (
        db.query(
            JobApplication.job_id.label("job_id"),
            func.count(JobApplication.id).label("approved_count"),
        )
        .filter(JobApplication.status == ApplicationStatus.APPROVED)
        .group_by(JobApplication.job_id)
        .subquery()
    )

    candidates = (
        db.query(Job, func.coalesce(approved_subq.c.approved_count, 0).label("approved_count"))
        .outerjoin(approved_subq, Job.id == approved_subq.c.job_id)
        .filter(
            Job.latitude.isnot(None),
            Job.longitude.isnot(None),
            Job.latitude.between(min_lat, max_lat),
            Job.longitude.between(min_lon, max_lon),
            or_(Job.end_date >= today, Job.end_date.is_(None)),
            func.coalesce(approved_subq.c.approved_count, 0) < Job.required_workers,
        )
        .all()
    )

    applied_job_ids = {
        row[0]
        for row in db.query(JobApplication.job_id)
        .filter(JobApplication.worker_id == worker_id)
        .all()
    }

    matches = []
    for job, approved_count in candidates:
        if _job_end_date(job) < today:
            continue
        dist = haversine(worker.latitude, worker.longitude, job.latitude, job.longitude)
        if dist <= SEARCH_RADIUS_KM:
            job_data = JobSchema.model_validate(job).model_dump()
            job_data["already_applied"] = job.id in applied_job_ids
            job_data["distance_km"] = round(dist, 2)
            job_data["spots_remaining"] = max(job.required_workers - approved_count, 0)
            matches.append((dist, job_data))

    matches.sort(key=lambda item: item[0])
    return [item[1] for item in matches]


@router.post("/apply/{job_id}/{worker_id}")
def apply_for_job(
    job_id: UUID,
    worker_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Apply for a job with DB-backed uniqueness and overlap protection."""
    if current_user.id != worker_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to apply on behalf of another user",
        )
    if current_user.role.value != "WORKER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workers can apply for jobs",
        )

    # Lock worker row to serialize concurrent applications from the same worker
    db.query(User).filter(User.id == worker_id).with_for_update().first()

    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    if _job_end_date(job) < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This job has already expired",
        )

    approved_count = (
        db.query(func.count(JobApplication.id))
        .filter(
            JobApplication.job_id == job_id,
            JobApplication.status == ApplicationStatus.APPROVED,
        )
        .scalar()
    )
    if approved_count >= job.required_workers:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All required worker positions for this job are already filled",
        )

    existing = (
        db.query(JobApplication)
        .filter(
            JobApplication.job_id == job_id,
            JobApplication.worker_id == worker_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Already applied for this job",
        )

    conflict = check_worker_availability(worker_id, job, db)
    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Schedule conflict: you are already booked from {conflict.start_date} to {conflict.end_date}",
        )

    try:
        job_application = JobApplication(job_id=job_id, worker_id=worker_id)
        db.add(job_application)
        worker_availabilty_updation(worker_id, job, db)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Already applied or schedule conflict detected",
        )

    return {"message": "Job applied successfully"}
