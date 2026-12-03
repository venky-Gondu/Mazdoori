from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.db_config import get_db
from app.core.security import get_current_user
from app.models.job_applications import ApplicationStatus, JobApplication
from app.models.jobs import Job
from app.models.user import User
from app.models.worker_availability import WorkerAvailability
from app.schemas.application import ApplicationStatusEnum, JobApplicationSchema
from app.schemas.job import JobCreateSchema, JobSchema

router = APIRouter(prefix="/Jobs", tags=["Job"])


def _job_end_date(job: Job) -> date:
    if job.end_date is not None:
        return job.end_date
    return job.start_date + timedelta(days=job.duration_days - 1)


@router.post("/CreateJob", response_model=JobSchema, status_code=status.HTTP_201_CREATED)
def create_job(
    job_data: JobCreateSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new job posting. Only FARMER role users can create jobs."""
    if current_user.role.value != "FARMER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only farmers can post jobs",
        )

    computed_end_date = job_data.start_date + timedelta(days=job_data.duration_days - 1)
    new_job = Job(
        farmer_id=current_user.id,
        work_types=job_data.work_types,
        location=job_data.location,
        required_workers=job_data.required_workers,
        start_date=job_data.start_date,
        duration_days=job_data.duration_days,
        end_date=computed_end_date,
        wage_per_day=job_data.wage_per_day,
        latitude=job_data.latitude if job_data.latitude is not None else current_user.latitude,
        longitude=job_data.longitude if job_data.longitude is not None else current_user.longitude,
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)
    return JobSchema.model_validate(new_job)


@router.get("/UserJobs/{user_id}")
def get_farmers_jobs(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all jobs posted by a farmer with applicant and approved counts."""
    if current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access these jobs",
        )
    if current_user.role.value != "FARMER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a farmer",
        )

    jobs = db.query(Job).filter(Job.farmer_id == user_id).all()

    job_ids = [job.id for job in jobs]
    app_counts = {}
    approved_counts = {}
    if job_ids:
        counts = (
            db.query(JobApplication.job_id, func.count(JobApplication.id))
            .filter(JobApplication.job_id.in_(job_ids))
            .group_by(JobApplication.job_id)
            .all()
        )
        app_counts = dict(counts)

        app_approved = (
            db.query(JobApplication.job_id, func.count(JobApplication.id))
            .filter(
                JobApplication.job_id.in_(job_ids),
                JobApplication.status == ApplicationStatus.APPROVED,
            )
            .group_by(JobApplication.job_id)
            .all()
        )
        approved_counts = dict(app_approved)

    today = date.today()
    result = []
    for job in jobs:
        job_data = JobSchema.model_validate(job).model_dump()
        job_data["applicant_count"] = app_counts.get(job.id, 0)
        job_data["approved_count"] = approved_counts.get(job.id, 0)
        job_data["is_expired"] = _job_end_date(job) < today
        result.append(job_data)

    return result


@router.get("/Applicants/{job_id}")
def get_job_applicants(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all applicants for a specific job. Only the owning farmer can view."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view applicants for this job",
        )

    applications = db.query(JobApplication).filter(JobApplication.job_id == job_id).all()

    worker_ids = [app.worker_id for app in applications]
    workers = {}
    if worker_ids:
        worker_rows = db.query(User).filter(User.id.in_(worker_ids)).all()
        workers = {w.id: w for w in worker_rows}

    result = []
    for app in applications:
        worker = workers.get(app.worker_id)
        result.append(
            {
                "application_id": str(app.id),
                "worker_id": str(app.worker_id),
                "worker_phone": worker.phone if worker else "Unknown",
                "status": app.status.value if app.status else "pending",
            }
        )
    return result


@router.put("/UpdateJobApplicationStatus/{job_application_id}", response_model=JobApplicationSchema)
def update_job_application_status(
    job_application_id: UUID,
    status_param: ApplicationStatusEnum | None = None,
    status: ApplicationStatusEnum | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accept or reject a pending worker application.
    Enforces strict state transitions (pending -> approved/rejected only),
    checks required_workers capacity before approval, and releases
    worker availability upon rejection.
    """
    target_status = status if status is not None else status_param
    if target_status is None:
        raise HTTPException(status_code=422, detail="status query parameter is required")

    job_application = (
        db.query(JobApplication)
        .filter(JobApplication.id == job_application_id)
        .with_for_update()
        .first()
    )
    if not job_application:
        raise HTTPException(status_code=404, detail="Job application not found")

    job = db.query(Job).filter(Job.id == job_application.job_id).with_for_update().first()
    if not job or job.farmer_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to update this application status",
        )

    if target_status == ApplicationStatusEnum.PENDING:
        raise HTTPException(
            status_code=400,
            detail="Cannot transition application back to pending",
        )

    if job_application.status != ApplicationStatus.PENDING:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot change status of an already {job_application.status.value} application",
        )

    if target_status == ApplicationStatusEnum.APPROVED:
        if _job_end_date(job) < date.today():
            raise HTTPException(
                status_code=400,
                detail="Cannot approve application for an expired job",
            )
        approved_count = (
            db.query(func.count(JobApplication.id))
            .filter(
                JobApplication.job_id == job.id,
                JobApplication.status == ApplicationStatus.APPROVED,
            )
            .scalar()
        )
        if approved_count >= job.required_workers:
            raise HTTPException(
                status_code=409,
                detail="All required worker positions for this job are already filled",
            )
        job_application.status = ApplicationStatus.APPROVED
    elif target_status == ApplicationStatusEnum.REJECTED:
        job_application.status = ApplicationStatus.REJECTED
        db.query(WorkerAvailability).filter(
            WorkerAvailability.worker_id == job_application.worker_id,
            WorkerAvailability.job_id == job_application.job_id,
        ).delete(synchronize_session=False)

    db.commit()
    db.refresh(job_application)
    return JobApplicationSchema.model_validate(job_application)


@router.get("/MyApplications/{worker_id}")
def get_worker_applications(
    worker_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all applications for a worker with their current status."""
    if current_user.id != worker_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    applications = db.query(JobApplication).filter(JobApplication.worker_id == worker_id).all()

    job_ids = [app.job_id for app in applications]
    jobs = {}
    if job_ids:
        job_rows = db.query(Job).filter(Job.id.in_(job_ids)).all()
        jobs = {j.id: j for j in job_rows}

    result = []
    for app in applications:
        job = jobs.get(app.job_id)
        result.append(
            {
                "application_id": str(app.id),
                "job_id": str(app.job_id),
                "work_types": job.work_types if job else [],
                "location": job.location if job else "Unknown",
                "wage_per_day": job.wage_per_day if job else None,
                "start_date": str(job.start_date) if job else None,
                "duration_days": job.duration_days if job else None,
                "status": app.status.value if app.status else "pending",
            }
        )
    return result
