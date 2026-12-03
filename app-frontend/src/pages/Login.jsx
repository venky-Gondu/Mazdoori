import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Phone, ChevronRight, ArrowLeft, ShieldCheck } from 'lucide-react';
import { motion } from 'framer-motion';
import { api } from '../services/api';

const Login = () => {
    const [phone, setPhone] = useState('');
    const [error, setError] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const navigate = useNavigate();

    const handleSendOTP = async (e) => {
        e.preventDefault();
        if (phone.length !== 10) {
            setError('Enter a valid 10-digit mobile number');
            return;
        }

        setIsLoading(true);
        setError('');

        try {
            const res = await api.checkPhone(phone);
            navigate('/otp', {
                state: {
                    phone,
                    isRegistered: Boolean(res.is_registered),
                },
            });
        } catch (err) {
            setError(err.detail || 'Could not send OTP. Please try again.');
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="flex-1 flex flex-col p-6 bg-white">
            <button
                onClick={() => navigate('/welcome')}
                className="self-start p-2 rounded-full hover:bg-gray-100 text-gray-600"
                aria-label="Back"
            >
                <ArrowLeft className="w-6 h-6" />
            </button>

            <div className="mt-6 mb-10">
                <h2 className="text-3xl font-black text-gray-900 mb-2">Login / लॉगिन</h2>
                <p className="text-gray-500">Enter your 10-digit mobile number to receive an OTP.</p>
            </div>

            <form onSubmit={handleSendOTP} className="space-y-6">
                <div className="relative">
                    <div className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400 flex items-center gap-2">
                        <Phone className="w-5 h-5" />
                    </div>
                    <input
                        type="tel"
                        inputMode="numeric"
                        placeholder="9876543210"
                        maxLength={10}
                        value={phone}
                        onChange={(e) => setPhone(e.target.value.replace(/\D/g, ''))}
                        className="w-full bg-gray-50 border-2 border-gray-200 rounded-2xl py-5 pl-12 pr-4 text-2xl font-bold focus:border-indian-saffron focus:bg-white outline-none transition-all tracking-widest"
                    />
                </div>

                {error && (
                    <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-bold text-center">
                        {error}
                    </div>
                )}

                <motion.button
                    whileTap={{ scale: 0.98 }}
                    type="submit"
                    disabled={isLoading || phone.length !== 10}
                    className={`w-full py-5 rounded-2xl text-lg font-black shadow-premium flex items-center justify-center gap-2 text-white transition-colors ${
                        isLoading || phone.length !== 10
                            ? 'bg-gray-300 cursor-not-allowed'
                            : 'bg-indian-navy hover:bg-black'
                    }`}
                >
                    {isLoading ? 'Sending OTP...' : 'SEND OTP / ओटीपी भेजें'}
                    <ChevronRight className="w-6 h-6" />
                </motion.button>
            </form>

            <div className="mt-auto flex items-center justify-center gap-2 py-6 text-xs text-gray-400">
                <ShieldCheck className="w-4 h-4 text-indian-green" />
                <span>Protected by one-time SMS verification</span>
            </div>
        </div>
    );
};

export default Login;
