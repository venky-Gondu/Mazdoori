import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import {
    Briefcase,
    MapPin,
    Calendar,
    RefreshCw,
    CheckCircle2,
    Clock,
    XCircle,
    IndianRupee,
    LogOut,
    Users,
    AlertCircle,
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const STATUS_CONFIG = {
    pending: { label: 'Pending / बाकी', bg: 'bg-yellow-100', text: 'text-yellow-700', icon: Clock },
    approved: { label: 'Accepted / स्वीकृत', bg: 'bg-green-100', text: 'text-green-700', icon: CheckCircle2 },
    rejected: { label: 'Rejected / अस्वीकृत', bg: 'bg-red-100', text: 'text-red-700', icon: XCircle },
};

const WorkerDashboard = () => {
    const { user, logout } = useAuth();
    const [jobs, setJobs] = useState([]);
    const [myApps, setMyApps] = useState([]);
    const [loading, setLoading] = useState(true);
    const [applyingId, setApplyingId] = useState(null);
    const [activeTab, setActiveTab] = useState('browse');
    const [feedback, setFeedback] = useState(null);

    const fetchJobs = async () => {
        if (!user?.id) return;
        setLoading(true);
        try {
            const data = await api.getJobs(user.id);
            setJobs(Array.isArray(data) ? data : []);
        } catch (err) {
            setFeedback({ type: 'error', text: err.detail || 'Could not load nearby jobs.' });
        } finally {
            setLoading(false);
        }
    };

    const fetchMyApplications = async () => {
        if (!user?.id) return;
        try {
            const data = await api.getMyApplications(user.id);
            setMyApps(Array.isArray(data) ? data : []);
        } catch (err) {
            setFeedback({ type: 'error', text: err.detail || 'Could not load applications.' });
        }
    };

    useEffect(() => {
        fetchJobs();
        fetchMyApplications();
    }, [user]);

    const handleApply = async (jobId) => {
        if (applyingId) return;
        setApplyingId(jobId);
        setFeedback(null);
        try {
            await api.applyForJob(jobId, user.id);
            setFeedback({ type: 'success', text: 'Application submitted! / आवेदन सफल रहा' });
            fetchJobs();
            fetchMyApplications();
        } catch (err) {
            setFeedback({
                type: 'error',
                text: err.detail || 'Unable to apply for this job.',
            });
        } finally {
            setApplyingId(null);
        }
    };

    return (
        <div className="flex-1 flex flex-col bg-gray-50">
            <header className="bg-indian-navy p-6 pt-8 text-white rounded-b-[2.5rem] shadow-premium">
                <div className="flex justify-between items-start mb-5">
                    <div>
                        <h1 className="text-2xl font-black">Namaste! / नमस्ते!</h1>
                        <p className="opacity-80 text-sm font-medium">{user?.phone}</p>
                    </div>
                    <button
                        onClick={logout}
                        className="p-2.5 bg-white/10 rounded-full hover:bg-white/20 transition-colors"
                        aria-label="Logout"
                    >
                        <LogOut className="w-5 h-5" />
                    </button>
                </div>

                <div className="flex gap-2 bg-white/10 p-1 rounded-2xl">
                    <button
                        onClick={() => setActiveTab('browse')}
                        className={`flex-1 py-3 rounded-xl font-black text-sm transition-all ${
                            activeTab === 'browse' ? 'bg-white text-indian-navy shadow-lg' : 'text-white/75'
                        }`}
                    >
                        Browse Jobs ({jobs.length})
                    </button>
                    <button
                        onClick={() => {
                            setActiveTab('applied');
                            fetchMyApplications();
                        }}
                        className={`flex-1 py-3 rounded-xl font-black text-sm transition-all ${
                            activeTab === 'applied' ? 'bg-white text-indian-navy shadow-lg' : 'text-white/75'
                        }`}
                    >
                        My Applications ({myApps.length})
                    </button>
                </div>
            </header>

            <main className="p-5 flex-1 space-y-5">
                {feedback && (
                    <div
                        className={`p-3.5 rounded-2xl border text-sm font-bold flex items-center gap-2 ${
                            feedback.type === 'error'
                                ? 'bg-red-50 border-red-200 text-red-700'
                                : 'bg-green-50 border-green-200 text-green-700'
                        }`}
                    >
                        <AlertCircle className="w-4 h-4 shrink-0" />
                        <span>{feedback.text}</span>
                    </div>
                )}

                {activeTab === 'browse' && (
                    <>
                        <div className="flex justify-between items-center">
                            <h2 className="text-lg font-black text-gray-800 flex items-center gap-2">
                                <Briefcase className="w-5 h-5 text-indian-saffron" />
                                Jobs Within 5 km
                            </h2>
                            <button
                                onClick={fetchJobs}
                                className="text-indian-navy p-2 hover:bg-indian-navy/5 rounded-full"
                                aria-label="Refresh jobs"
                            >
                                <RefreshCw className={`w-5 h-5 ${loading ? 'animate-spin' : ''}`} />
                            </button>
                        </div>

                        <section className="space-y-4">
                            <AnimatePresence mode="popLayout">
                                {jobs.length === 0 && !loading && (
                                    <motion.div
                                        initial={{ opacity: 0 }}
                                        animate={{ opacity: 1 }}
                                        className="text-center py-16 bg-white rounded-3xl border-2 border-dashed border-gray-200"
                                    >
                                        <div className="w-14 h-14 bg-gray-50 rounded-full flex items-center justify-center mx-auto mb-3">
                                            <MapPin className="w-7 h-7 text-gray-300" />
                                        </div>
                                        <p className="text-gray-500 font-bold">No open jobs nearby / कोई काम नहीं मिला</p>
                                        <p className="text-xs text-gray-400 mt-1">Pull refresh later for new postings</p>
                                    </motion.div>
                                )}

                                {jobs.map((job) => (
                                    <motion.div
                                        key={job.id}
                                        layout
                                        initial={{ y: 10, opacity: 0 }}
                                        animate={{ y: 0, opacity: 1 }}
                                        className="bg-white p-5 rounded-3xl shadow-premium border border-gray-100"
                                    >
                                        <div className="flex justify-between items-start mb-3">
                                            <div>
                                                <h3 className="text-xl font-black text-gray-900 leading-tight">
                                                    {job.work_types?.join(', ')}
                                                </h3>
                                                <div className="flex items-center gap-1.5 text-gray-500 mt-1 text-sm font-medium">
                                                    <MapPin className="w-4 h-4 text-gray-400" />
                                                    {job.location}
                                                </div>
                                            </div>
                                            <div className="bg-indian-saffron/10 px-3 py-1 rounded-full text-indian-saffron font-black text-xs">
                                                {job.distance_km !== undefined ? `${job.distance_km} km` : '5 km'}
                                            </div>
                                        </div>

                                        <div className="flex flex-wrap items-center gap-2.5 mb-4 text-xs font-bold">
                                            <div className="flex items-center gap-1.5 text-gray-700 bg-gray-100 px-3 py-1.5 rounded-xl">
                                                <Calendar className="w-3.5 h-3.5" />
                                                {job.start_date} · {job.duration_days}d
                                            </div>
                                            {job.spots_remaining !== undefined && (
                                                <div className="flex items-center gap-1.5 text-blue-700 bg-blue-50 px-3 py-1.5 rounded-xl">
                                                    <Users className="w-3.5 h-3.5" />
                                                    {job.spots_remaining} spots left
                                                </div>
                                            )}
                                            {job.wage_per_day && (
                                                <div className="flex items-center gap-1 text-indian-green bg-green-50 px-3 py-1.5 rounded-xl">
                                                    <IndianRupee className="w-3.5 h-3.5" />
                                                    {job.wage_per_day}/day
                                                </div>
                                            )}
                                        </div>

                                        {job.already_applied ? (
                                            <div className="w-full py-3.5 rounded-2xl font-black text-base flex items-center justify-center gap-2 bg-gray-100 text-gray-500">
                                                <CheckCircle2 className="w-5 h-5" />
                                                Applied / आवेदन किया
                                            </div>
                                        ) : (
                                            <motion.button
                                                whileTap={{ scale: 0.97 }}
                                                onClick={() => handleApply(job.id)}
                                                disabled={applyingId === job.id}
                                                className={`w-full py-3.5 rounded-2xl font-black text-base shadow-premium flex items-center justify-center gap-2 ${
                                                    applyingId === job.id
                                                        ? 'bg-gray-100 text-gray-400'
                                                        : 'bg-indian-green text-white hover:bg-green-700'
                                                }`}
                                            >
                                                {applyingId === job.id ? 'Applying...' : 'APPLY / काम लें'}
                                                {applyingId !== job.id && <CheckCircle2 className="w-5 h-5" />}
                                            </motion.button>
                                        )}
                                    </motion.div>
                                ))}
                            </AnimatePresence>
                        </section>
                    </>
                )}

                {activeTab === 'applied' && (
                    <section className="space-y-4">
                        <h2 className="text-lg font-black text-gray-800 flex items-center gap-2">
                            <Briefcase className="w-5 h-5 text-indian-navy" />
                            My Applications / मेरे आवेदन
                        </h2>

                        {myApps.length === 0 && (
                            <div className="text-center py-16 bg-white rounded-3xl border-2 border-dashed border-gray-200">
                                <p className="text-gray-400 font-bold">No applications yet</p>
                            </div>
                        )}

                        {myApps.map((app) => {
                            const cfg = STATUS_CONFIG[app.status] || STATUS_CONFIG.pending;
                            const StatusIcon = cfg.icon;
                            return (
                                <motion.div
                                    key={app.application_id}
                                    initial={{ opacity: 0, y: 8 }}
                                    animate={{ opacity: 1, y: 0 }}
                                    className="bg-white p-5 rounded-2xl shadow-premium border border-gray-100"
                                >
                                    <div className="flex justify-between items-start mb-2">
                                        <h3 className="text-lg font-black text-gray-900">
                                            {app.work_types?.join(', ')}
                                        </h3>
                                        <div
                                            className={`${cfg.bg} ${cfg.text} px-3 py-1 rounded-full text-xs font-black flex items-center gap-1`}
                                        >
                                            <StatusIcon className="w-3.5 h-3.5" />
                                            {cfg.label}
                                        </div>
                                    </div>
                                    <div className="flex flex-wrap items-center gap-3 text-xs text-gray-500 font-semibold">
                                        <span className="flex items-center gap-1">
                                            <MapPin className="w-3.5 h-3.5" /> {app.location}
                                        </span>
                                        {app.start_date && (
                                            <span className="flex items-center gap-1">
                                                <Calendar className="w-3.5 h-3.5" /> {app.start_date} ({app.duration_days}d)
                                            </span>
                                        )}
                                        {app.wage_per_day && (
                                            <span className="text-indian-green font-black flex items-center gap-0.5">
                                                <IndianRupee className="w-3.5 h-3.5" /> {app.wage_per_day}/day
                                            </span>
                                        )}
                                    </div>
                                </motion.div>
                            );
                        })}
                    </section>
                )}
            </main>
        </div>
    );
};

export default WorkerDashboard;
