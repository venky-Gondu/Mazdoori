from datetime import date, datetime, timedelta, timezone
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.job_applications import JobApplication
from app.models.otp import OTPRecord
from app.models.worker_availability import WorkerAvailability


def _register_and_clear_cooldown(client, db_session, mock_sms, phone, role, lat=17.3850, lon=78.4867):
    res = client.post("/userauth/check_phone", json={"phone": phone})
    assert res.status_code == 200
    otp = mock_sms[phone]
    reg = client.post(
        "/userauth/verify-register",
        json={"phone": phone, "otp": otp, "role": role, "latitude": lat, "longitude": lon},
    )
    assert reg.status_code == 201
    # Reset last_sent_at in test DB when simulating a later login
    rec = db_session.query(OTPRecord).filter(OTPRecord.phone == phone).first()
    if rec:
        rec.last_sent_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db_session.commit()
    return reg.json()


def test_regression_check_phone_never_returns_jwt_for_existing_user(client, db_session, mock_sms):
    """Regression: /userauth/check_phone must NEVER issue a JWT without OTP verification."""
    phone = "9111111111"
    _register_and_clear_cooldown(client, db_session, mock_sms, phone, "FARMER")

    login_init = client.post("/userauth/check_phone", json={"phone": phone})
    assert login_init.status_code == 200
    body = login_init.json()
    assert body["is_registered"] is True
    assert "access_token" not in body

    # Must verify OTP via /verify-login to obtain JWT
    otp = mock_sms[phone]
    verify_res = client.post("/userauth/verify-login", json={"phone": phone, "otp": otp})
    assert verify_res.status_code == 200
    assert "access_token" in verify_res.json()


def test_regression_otp_bruteforce_and_rate_limit(client, mock_sms):
    """Regression: OTP brute-force and resend flooding must be blocked with HTTP 429."""
    phone = "9111111112"
    res = client.post("/userauth/check_phone", json={"phone": phone})
    assert res.status_code == 200

    # Immediate resend must be rate-limited
    resend = client.post("/userauth/check_phone", json={"phone": phone})
    assert resend.status_code == 429

    # 5 wrong attempts lock the OTP
    wrong_otp = "000000" if mock_sms[phone] != "000000" else "999999"
    for _ in range(4):
        r = client.post("/userauth/verify-login", json={"phone": phone, "otp": wrong_otp})
        assert r.status_code == 400
    r5 = client.post("/userauth/verify-login", json={"phone": phone, "otp": wrong_otp})
    assert r5.status_code == 429


def test_regression_job_search_excludes_expired_full_and_far_jobs(client, db_session, mock_sms):
    """Regression: Job search must exclude expired, full, and >5km jobs."""
    farmer = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111113", "FARMER")
    worker1 = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111114", "WORKER")
    worker2 = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111115", "WORKER")

    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    w1_headers = {"Authorization": f"Bearer {worker1['access_token']}"}
    w2_headers = {"Authorization": f"Bearer {worker2['access_token']}"}

    # 1. Expired job
    client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["ExpiredWork"],
            "location": "Old Farm",
            "required_workers": 2,
            "start_date": str(date.today() - timedelta(days=5)),
            "duration_days": 2,
            "wage_per_day": 300.0,
        },
    )

    # 2. Far job (> 5km away, ~15km north)
    client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["FarWork"],
            "location": "Distant Farm",
            "required_workers": 2,
            "start_date": str(date.today() + timedelta(days=1)),
            "duration_days": 2,
            "wage_per_day": 300.0,
            "latitude": 17.55,
            "longitude": 78.4867,
        },
    )

    # 3. Valid job with capacity 1 that becomes full
    full_job = client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["FullWork"],
            "location": "Near Farm",
            "required_workers": 1,
            "start_date": str(date.today() + timedelta(days=1)),
            "duration_days": 2,
            "wage_per_day": 500.0,
        },
    ).json()

    # 4. Valid open job
    open_job = client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["OpenWork"],
            "location": "Near Farm",
            "required_workers": 2,
            "start_date": str(date.today() + timedelta(days=10)),
            "duration_days": 2,
            "wage_per_day": 500.0,
        },
    ).json()

    # Worker 1 applies to full_job and gets approved
    assert client.post(f"/Finding/apply/{full_job['id']}/{worker1['user']['id']}", headers=w1_headers).status_code == 200
    apps = client.get(f"/Jobs/Applicants/{full_job['id']}", headers=f_headers).json()
    assert client.put(
        f"/Jobs/UpdateJobApplicationStatus/{apps[0]['application_id']}?status=approved",
        headers=f_headers,
    ).status_code == 200

    # Worker 2 searches for jobs: only OpenWork should appear
    feed = client.get(f"/Finding/jobs/{worker2['user']['id']}", headers=w2_headers).json()
    assert len(feed) == 1
    assert feed[0]["id"] == open_job["id"]


def test_regression_duplicate_application_and_db_unique_constraint(client, db_session, mock_sms):
    """Regression: Duplicate applications return 409 and DB enforces unique (job_id, worker_id)."""
    farmer = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111116", "FARMER")
    worker = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111117", "WORKER")
    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}

    job = client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["Harvest"],
            "location": "Farm",
            "required_workers": 2,
            "start_date": str(date.today() + timedelta(days=1)),
            "duration_days": 2,
            "wage_per_day": 450.0,
        },
    ).json()

    assert client.post(f"/Finding/apply/{job['id']}/{worker['user']['id']}", headers=w_headers).status_code == 200
    dup = client.post(f"/Finding/apply/{job['id']}/{worker['user']['id']}", headers=w_headers)
    assert dup.status_code == 409

    # Verify DB-level unique constraint rejects direct duplicate insert
    db_session.add(JobApplication(job_id=uuid.UUID(job["id"]), worker_id=uuid.UUID(worker["user"]["id"])))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_regression_capacity_check_rejection_releases_availability_and_transition_rules(
    client, db_session, mock_sms
):
    """
    Regression:
    - Approval checks required_workers (409 when full).
    - Rejection releases WorkerAvailability so worker can apply to overlapping job.
    - Status transitions cannot mutate approved/rejected or revert to pending.
    """
    farmer = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111118", "FARMER")
    worker1 = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111119", "WORKER")
    worker2 = _register_and_clear_cooldown(client, db_session, mock_sms, "9111111120", "WORKER")

    f_headers = {"Authorization": f"Bearer {farmer['access_token']}"}
    w1_headers = {"Authorization": f"Bearer {worker1['access_token']}"}
    w2_headers = {"Authorization": f"Bearer {worker2['access_token']}"}

    start = date.today() + timedelta(days=2)
    job1 = client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["Sowing"],
            "location": "Farm A",
            "required_workers": 1,
            "start_date": str(start),
            "duration_days": 3,
            "wage_per_day": 500.0,
        },
    ).json()

    job2 = client.post(
        "/Jobs/CreateJob",
        headers=f_headers,
        json={
            "work_types": ["Watering"],
            "location": "Farm B",
            "required_workers": 1,
            "start_date": str(start),
            "duration_days": 2,
            "wage_per_day": 500.0,
        },
    ).json()

    # Both workers apply to job1
    assert client.post(f"/Finding/apply/{job1['id']}/{worker1['user']['id']}", headers=w1_headers).status_code == 200
    assert client.post(f"/Finding/apply/{job1['id']}/{worker2['user']['id']}", headers=w2_headers).status_code == 200

    # Worker 2 is currently blocked from overlapping job2
    overlap_res = client.post(f"/Finding/apply/{job2['id']}/{worker2['user']['id']}", headers=w2_headers)
    assert overlap_res.status_code == 409

    apps = client.get(f"/Jobs/Applicants/{job1['id']}", headers=f_headers).json()
    app_by_worker = {a["worker_id"]: a["application_id"] for a in apps}
    app1_id = app_by_worker[worker1["user"]["id"]]
    app2_id = app_by_worker[worker2["user"]["id"]]

    # Approve worker 1 (fills required_workers = 1)
    assert client.put(f"/Jobs/UpdateJobApplicationStatus/{app1_id}?status=approved", headers=f_headers).status_code == 200

    # Approving worker 2 must fail with 409 because job1 is at capacity
    over_cap = client.put(f"/Jobs/UpdateJobApplicationStatus/{app2_id}?status=approved", headers=f_headers)
    assert over_cap.status_code == 409

    # Transitioning already-approved app1 to rejected must fail with 409
    bad_trans = client.put(f"/Jobs/UpdateJobApplicationStatus/{app1_id}?status=rejected", headers=f_headers)
    assert bad_trans.status_code == 409

    # Transitioning back to pending must fail with 400
    bad_pending = client.put(f"/Jobs/UpdateJobApplicationStatus/{app2_id}?status=pending", headers=f_headers)
    assert bad_pending.status_code == 400

    # Reject worker 2 -> must release WorkerAvailability!
    assert client.put(f"/Jobs/UpdateJobApplicationStatus/{app2_id}?status=rejected", headers=f_headers).status_code == 200

    # Transitioning already-rejected app2 to approved must fail with 409
    assert client.put(f"/Jobs/UpdateJobApplicationStatus/{app2_id}?status=approved", headers=f_headers).status_code == 409

    # Verify WorkerAvailability was deleted and worker 2 can now apply to job2!
    avail_count = (
        db_session.query(WorkerAvailability)
        .filter(
            WorkerAvailability.worker_id == uuid.UUID(worker2["user"]["id"]),
            WorkerAvailability.job_id == uuid.UUID(job1["id"]),
        )
        .count()
    )
    assert avail_count == 0
    assert client.post(f"/Finding/apply/{job2['id']}/{worker2['user']['id']}", headers=w2_headers).status_code == 200
