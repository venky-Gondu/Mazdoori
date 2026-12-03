const BASE_URL = import.meta.env.VITE_API_URL || `http://${window.location.hostname}:8000`;

const getHeaders = () => {
    const token = localStorage.getItem('access_token');
    return {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
};

async function request(path, options = {}) {
    const res = await fetch(`${BASE_URL}${path}`, options);
    let data = null;
    try {
        data = await res.json();
    } catch {
        data = null;
    }

    if (!res.ok) {
        if (res.status === 401) {
            localStorage.removeItem('access_token');
            localStorage.removeItem('user_role');
            localStorage.removeItem('user_data');
        }
        const err = new Error(data?.detail || `Request failed (${res.status})`);
        err.status = res.status;
        err.detail = data?.detail || 'Something went wrong';
        throw err;
    }

    return data;
}

export const api = {
    checkPhone: (phone) =>
        request('/userauth/check_phone', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ phone }),
        }),

    verifyLogin: (data) =>
        request('/userauth/verify-login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
        }),

    verifyRegister: (data) =>
        request('/userauth/verify-register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
        }),

    getJobs: (workerId) =>
        request(`/Finding/jobs/${workerId}`, {
            headers: getHeaders(),
        }),

    applyForJob: (jobId, workerId) =>
        request(`/Finding/apply/${jobId}/${workerId}`, {
            method: 'POST',
            headers: getHeaders(),
        }),

    getFarmerJobs: (farmerId) =>
        request(`/Jobs/UserJobs/${farmerId}`, {
            headers: getHeaders(),
        }),

    createJob: (jobData) =>
        request('/Jobs/CreateJob', {
            method: 'POST',
            headers: getHeaders(),
            body: JSON.stringify(jobData),
        }),

    getJobApplicants: (jobId) =>
        request(`/Jobs/Applicants/${jobId}`, {
            headers: getHeaders(),
        }),

    updateApplicationStatus: (appId, status) =>
        request(`/Jobs/UpdateJobApplicationStatus/${appId}?status=${status}`, {
            method: 'PUT',
            headers: getHeaders(),
        }),

    getMyApplications: (workerId) =>
        request(`/Jobs/MyApplications/${workerId}`, {
            headers: getHeaders(),
        }),
};
