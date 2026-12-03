import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Lock, ShieldCheck, RefreshCw, ArrowLeft, Tractor, Users, MapPin } from 'lucide-react';
import { motion } from 'framer-motion';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

const OTP = () => {
    const [otp, setOtp] = useState('');
    const [error, setError] = useState('');
    const [info, setInfo] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [cooldown, setCooldown] = useState(60);

    const navigate = useNavigate();
    const location = useLocation();
    const { login, role, setRole, coords, saveLocation } = useAuth();

    const phone = location.state?.phone || '';
    const isRegistered = location.state?.isRegistered ?? true;

    useEffect(() => {
        if (!phone) {
            navigate('/login', { replace: true });
        }
    }, [phone, navigate]);

    useEffect(() => {
        if (cooldown <= 0) return;
        const timer = setTimeout(() => setCooldown((c) => c - 1), 1000);
        return () => clearTimeout(timer);
    }, [cooldown]);

    const handleCaptureLocation = () => {
        if ('geolocation' in navigator) {
            navigator.geolocation.getCurrentPosition(
                (pos) => {
                    saveLocation(pos.coords.latitude, pos.coords.longitude);
                    setError('');
                },
                () => setError('Please allow location access to complete registration.'),
                { enableHighAccuracy: true, timeout: 10000 }
            );
        }
    };

    const handleResend = async () => {
        if (cooldown > 0) return;
        setError('');
        setInfo('');
        try {
            await api.checkPhone(phone);
            setCooldown(60);
            setInfo('A new OTP has been sent.');
        } catch (err) {
            setError(err.detail || 'Could not resend OTP yet.');
        }
    };

    const handleVerify = async (e) => {
        e.preventDefault();
        if (otp.length !== 6) {
            setError('Enter the 6-digit OTP');
            return;
        }

        if (!isRegistered && (!role || !coords?.latitude || !coords?.longitude)) {
            setError('Please select your role and enable location to register.');
            return;
        }

        setIsLoading(true);
        setError('');
        setInfo('');

        try {
            const res = isRegistered
                ? await api.verifyLogin({ phone, otp })
                : await api.verifyRegister({
                      phone,
                      otp,
                      role,
                      latitude: coords.latitude,
                      longitude: coords.longitude,
                  });

            if (res.access_token && res.user) {
                login(res.user, res.access_token);
                navigate('/dashboard', { replace: true });
            }
        } catch (err) {
            setError(err.detail || 'Verification failed. Please try again.');
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="flex-1 flex flex-col p-6 bg-white">
            <button
                onClick={() => navigate('/login')}
                className="self-start p-2 rounded-full hover:bg-gray-100 text-gray-600"
                aria-label="Back"
            >
                <ArrowLeft className="w-6 h-6" />
            </button>

            <div className="mt-6 mb-8">
                <h2 className="text-3xl font-black text-gray-900 mb-2">Verify / सत्यापन</h2>
                <p className="text-gray-500">
                    Enter the 6-digit OTP sent to{' '}
                    <span className="text-indian-navy font-bold">{phone}</span>
                </p>
            </div>

            {!isRegistered && (!role || !coords) && (
                <div className="mb-6 p-4 rounded-2xl bg-orange-50 border border-orange-200 space-y-3">
                    <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">
                        New Account Setup / नया खाता
                    </p>
                    {!role && (
                        <div className="grid grid-cols-2 gap-2">
                            <button
                                type="button"
                                onClick={() => setRole('FARMER')}
                                className="py-2.5 px-3 rounded-xl bg-white border border-gray-200 font-bold text-sm flex items-center justify-center gap-2 hover:border-indian-green"
                            >
                                <Tractor className="w-4 h-4 text-indian-green" /> Farmer
                            </button>
                            <button
                                type="button"
                                onClick={() => setRole('WORKER')}
                                className="py-2.5 px-3 rounded-xl bg-white border border-gray-200 font-bold text-sm flex items-center justify-center gap-2 hover:border-indian-navy"
                            >
                                <Users className="w-4 h-4 text-indian-navy" /> Worker
                            </button>
                        </div>
                    )}
                    {!coords && (
                        <button
                            type="button"
                            onClick={handleCaptureLocation}
                            className="w-full py-2.5 px-3 rounded-xl bg-indian-saffron text-white font-bold text-sm flex items-center justify-center gap-2"
                        >
                            <MapPin className="w-4 h-4" /> Enable Location
                        </button>
                    )}
                </div>
            )}

            <form onSubmit={handleVerify} className="space-y-6 text-center">
                <div className="relative">
                    <div className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400">
                        <Lock className="w-5 h-5" />
                    </div>
                    <input
                        type="text"
                        inputMode="numeric"
                        placeholder="------"
                        maxLength={6}
                        value={otp}
                        onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
                        className="w-full bg-gray-50 border-2 border-gray-200 rounded-2xl py-5 text-center text-3xl font-black focus:border-indian-green focus:bg-white outline-none transition-all tracking-[0.6em] pl-8"
                    />
                </div>

                {error && (
                    <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-bold">
                        {error}
                    </div>
                )}

                {info && (
                    <div className="p-3 rounded-xl bg-green-50 border border-green-200 text-green-700 text-sm font-bold">
                        {info}
                    </div>
                )}

                <motion.button
                    whileTap={{ scale: 0.98 }}
                    type="submit"
                    disabled={isLoading || otp.length !== 6}
                    className={`w-full py-5 rounded-2xl text-lg font-black shadow-premium flex items-center justify-center gap-2 text-white ${
                        isLoading || otp.length !== 6
                            ? 'bg-gray-300 cursor-not-allowed'
                            : 'bg-indian-green hover:bg-green-700'
                    }`}
                >
                    {isLoading ? 'Verifying...' : 'VERIFY & CONTINUE'}
                    <ShieldCheck className="w-6 h-6" />
                </motion.button>
            </form>

            <div className="mt-8 flex items-center justify-between text-sm">
                <button
                    onClick={() => navigate('/login')}
                    className="text-gray-500 font-bold hover:text-gray-800"
                >
                    Change Number
                </button>
                <button
                    onClick={handleResend}
                    disabled={cooldown > 0}
                    className={`font-bold flex items-center gap-1.5 ${
                        cooldown > 0 ? 'text-gray-400 cursor-not-allowed' : 'text-indian-navy hover:underline'
                    }`}
                >
                    <RefreshCw className="w-4 h-4" />
                    {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend OTP'}
                </button>
            </div>
        </div>
    );
};

export default OTP;
