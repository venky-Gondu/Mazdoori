import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { MapPin, Navigation, ArrowLeft } from 'lucide-react';
import { motion } from 'framer-motion';

const LocationPrompt = () => {
    const { saveLocation } = useAuth();
    const navigate = useNavigate();
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');

    const requestLocation = () => {
        setLoading(true);
        setError('');
        if ('geolocation' in navigator) {
            navigator.geolocation.getCurrentPosition(
                (position) => {
                    saveLocation(position.coords.latitude, position.coords.longitude);
                    setLoading(false);
                    navigate('/login');
                },
                () => {
                    setLoading(false);
                    setError('Location permission denied. Please allow GPS access and try again.');
                },
                { enableHighAccuracy: true, timeout: 10000 }
            );
        } else {
            setLoading(false);
            setError('Location services are not supported by this browser.');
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

            <div className="flex-1 flex flex-col justify-center text-center px-2">
                <motion.div
                    initial={{ y: 16, opacity: 0 }}
                    animate={{ y: 0, opacity: 1 }}
                    className="mb-8"
                >
                    <div className="mx-auto w-24 h-24 bg-indian-saffron/10 rounded-full flex items-center justify-center mb-6">
                        <MapPin className="w-12 h-12 text-indian-saffron" />
                    </div>
                    <h2 className="text-3xl font-black text-gray-900 mb-3">
                        Your Location / आपका स्थान
                    </h2>
                    <p className="text-gray-500 text-base leading-relaxed">
                        We match jobs strictly within <span className="text-indian-green font-bold">5 km</span> of your location.
                    </p>
                </motion.div>

                {error && (
                    <div className="mb-5 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-semibold">
                        {error}
                    </div>
                )}

                <motion.button
                    whileTap={{ scale: 0.97 }}
                    onClick={requestLocation}
                    disabled={loading}
                    className={`w-full py-5 rounded-2xl text-lg font-black shadow-premium flex items-center justify-center gap-3 text-white ${
                        loading ? 'bg-gray-300' : 'bg-indian-saffron hover:bg-orange-600'
                    }`}
                >
                    <Navigation className={`w-6 h-6 ${loading ? 'animate-spin' : ''}`} />
                    {loading ? 'Finding location...' : 'ENABLE LOCATION / स्थान चालू करें'}
                </motion.button>
            </div>
        </div>
    );
};

export default LocationPrompt;
