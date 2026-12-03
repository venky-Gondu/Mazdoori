from datetime import date, timedelta


def _register_user(client, mock_sms, phone, role, lat=17.3850, lon=78.4867):
    res = client.post("/userauth/check_phone", json={"phone": phone})
    assert res.status_code == 200
    data = res.json()
    assert data["is_registered"] is False
    assert "access_token" not in data

    otp = mock_sms[phone]
    reg = client.post(
        "/userauth/verify-register",
        json={
            "phone": phone,
            "otp": otp,
            "role": role,
            "latitude": lat,
            "longitude": lon,
        },
    )
    assert reg.status_code == 201
    return reg.json()


def test_full_end_to_end_job_matching_lifecycle(client, mock_sms):
    farmer_auth = _register_user(client, mock_sms, "9000000001", "FARMER")
    worker_auth = _register_user(client, mock_sms, "9000000002", "WORKER", lat=17.3900, lon=78.4900)

    farmer_headers = {"Authorization": f"Bearer {farmer_auth['access_token']}"}
    worker_headers = {"Authorization": f"Bearer {worker_auth['access_token']}"}
    farmer_id = farmer_auth["user"]["id"]
    worker_id = worker_auth["user"]["id"]

    # Farmer creates a job
    job_res = client.post(
        "/Jobs/CreateJob",
        headers=farmer_headers,
        json={
            "work_types": ["Harvest"],
            "location": "My Farm",
            "required_workers": 2,
            "start_date": str(date.today() + timedelta(days=1)),
            "duration_days": 3,
            "wage_per_day": 550.0,
        },
    )
    assert job_res.status_code == 201
    job = job_res.json()
    job_id = job["id"]

    # Worker discovers job within 5km
    feed_res = client.get(f"/Finding/jobs/{worker_id}", headers=worker_headers)
    assert feed_res.status_code == 200
    feed = feed_res.json()
    assert len(feed) == 1
    assert feed[0]["id"] == job_id
    assert feed[0]["already_applied"] is False
    assert feed[0]["spots_remaining"] == 2
    assert "distance_km" in feed[0]

    # Worker applies
    apply_res = client.post(f"/Finding/apply/{job_id}/{worker_id}", headers=worker_headers)
    assert apply_res.status_code == 200

    # Farmer checks applicants
    apps_res = client.get(f"/Jobs/Applicants/{job_id}", headers=farmer_headers)
    assert apps_res.status_code == 200
    apps = apps_res.json()
    assert len(apps) == 1
    app_id = apps[0]["application_id"]
    assert apps[0]["status"] == "pending"

    # Farmer approves worker
    upd_res = client.put(
        f"/Jobs/UpdateJobApplicationStatus/{app_id}?status=approved",
        headers=farmer_headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["status"] == "approved"

    # Worker sees approved status in MyApplications
    my_apps = client.get(f"/Jobs/MyApplications/{worker_id}", headers=worker_headers).json()
    assert len(my_apps) == 1
    assert my_apps[0]["status"] == "approved"

    # Farmer sees updated counts
    farmer_jobs = client.get(f"/Jobs/UserJobs/{farmer_id}", headers=farmer_headers).json()
    assert farmer_jobs[0]["applicant_count"] == 1
    assert farmer_jobs[0]["approved_count"] == 1


def test_rbac_and_authorization_boundaries(client, mock_sms):
    farmer1 = _register_user(client, mock_sms, "9000000011", "FARMER")
    farmer2 = _register_user(client, mock_sms, "9000000012", "FARMER")
    worker = _register_user(client, mock_sms, "9000000013", "WORKER")

    f1_headers = {"Authorization": f"Bearer {farmer1['access_token']}"}
    f2_headers = {"Authorization": f"Bearer {farmer2['access_token']}"}
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}

    # Unauthenticated access rejected
    assert client.get(f"/Finding/jobs/{worker['user']['id']}").status_code in (401, 403)

    # Worker cannot create a job
    res = client.post(
        "/Jobs/CreateJob",
        headers=w_headers,
        json={
            "work_types": ["Sowing"],
            "location": "Farm",
            "required_workers": 1,
            "start_date": str(date.today()),
            "duration_days": 1,
            "wage_per_day": 400.0,
        },
    )
    assert res.status_code == 403

    # Farmer 1 creates job
    job = client.post(
        "/Jobs/CreateJob",
        headers=f1_headers,
        json={
            "work_types": ["Sowing"],
            "location": "Farm",
            "required_workers": 1,
            "start_date": str(date.today()),
            "duration_days": 1,
            "wage_per_day": 400.0,
        },
    ).json()

    # Farmer 2 cannot view Farmer 1's applicants
    assert client.get(f"/Jobs/Applicants/{job['id']}", headers=f2_headers).status_code == 403

    # Farmer cannot browse worker job feed
    assert client.get(f"/Finding/jobs/{farmer1['user']['id']}", headers=f1_headers).status_code == 403


def test_security_headers_and_cors(client):
    res = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Untrusted origin must NOT be echoed
    bad_res = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert bad_res.headers.get("access-control-allow-origin") is None
