import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Tractor, Users, Sprout, LogIn } from 'lucide-react';
import { motion } from 'framer-motion';

const Welcome = () => {
    const { setRole } = useAuth();
    const navigate = useNavigate();

    const handleRoleSelect = (selectedRole) => {
        setRole(selectedRole);
        navigate('/location');
    };

    return (
        <div className="flex-1 flex flex-col justify-between p-6 bg-gradient-to-b from-orange-50/60 via-white to-green-50/40">
            <div className="mt-8 text-center">
                <motion.div
                    initial={{ scale: 0.85, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    className="inline-flex p-4 bg-indian-green/10 rounded-3xl mb-4"
                >
                    <Sprout className="w-12 h-12 text-indian-green" />
                </motion.div>
                <h1 className="text-4xl font-black text-gray-900 tracking-tight">Mazdoori</h1>
                <p className="text-base text-gray-500 font-semibold mt-1">
                    मजदूरी · Connecting Farms & Workers
                </p>
            </div>

            <div className="my-auto py-8 space-y-5">
                <div className="text-center">
                    <h2 className="text-2xl font-black text-gray-900">Get Started / शुरू करें</h2>
                    <p className="text-sm text-gray-500 mt-1">Choose your role to register</p>
                </div>

                <div className="grid grid-cols-2 gap-4">
                    <motion.button
                        whileTap={{ scale: 0.96 }}
                        onClick={() => handleRoleSelect('FARMER')}
                        className="bg-white rounded-3xl p-6 shadow-premium border-2 border-green-100 hover:border-indian-green flex flex-col items-center text-center transition-all"
                    >
                        <div className="w-16 h-16 rounded-2xl bg-indian-green/10 flex items-center justify-center mb-3">
                            <Tractor className="w-9 h-9 text-indian-green" />
                        </div>
                        <span className="text-lg font-black text-gray-900">Farmer</span>
                        <span className="text-sm font-bold text-indian-green">(किसान)</span>
                        <span className="text-xs text-gray-400 mt-2">Hire workers</span>
                    </motion.button>

                    <motion.button
                        whileTap={{ scale: 0.96 }}
                        onClick={() => handleRoleSelect('WORKER')}
                        className="bg-white rounded-3xl p-6 shadow-premium border-2 border-blue-100 hover:border-indian-navy flex flex-col items-center text-center transition-all"
                    >
                        <div className="w-16 h-16 rounded-2xl bg-indian-navy/10 flex items-center justify-center mb-3">
                            <Users className="w-9 h-9 text-indian-navy" />
                        </div>
                        <span className="text-lg font-black text-gray-900">Worker</span>
                        <span className="text-sm font-bold text-indian-navy">(मजदूर)</span>
                        <span className="text-xs text-gray-400 mt-2">Find nearby work</span>
                    </motion.button>
                </div>
            </div>

            <div className="pb-4 space-y-3">
                <button
                    onClick={() => navigate('/login')}
                    className="w-full py-4 rounded-2xl bg-gray-900 text-white font-bold text-base flex items-center justify-center gap-2 hover:bg-black transition-colors"
                >
                    <LogIn className="w-5 h-5" />
                    Already Registered? Login / लॉगिन करें
                </button>
                <p className="text-center text-xs text-gray-400 font-medium">
                    Simple. Local. Verified by OTP.
                </p>
            </div>
        </div>
    );
};

export default Welcome;
