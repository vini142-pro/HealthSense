import { useState, type FormEvent } from 'react';
import { KeyRound, ShieldCheck, Smartphone, UserCheck, X } from 'lucide-react';
import {
  loginAccount,
  registerAccount,
  requestOtp,
  setAuthToken,
  verifyOtp,
} from '../api/client';
import type { UserAccount } from '../types/triage';

interface AuthModalProps {
  onAuthenticated: (user: UserAccount) => void;
  onContinueAsGuest: () => void;
  onClose: () => void;
}

type AuthTab = 'login' | 'register' | 'otp';

export function AuthModal({ onAuthenticated, onContinueAsGuest, onClose }: AuthModalProps) {
  const [tab, setTab] = useState<AuthTab>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');

  const [otpTarget, setOtpTarget] = useState('');
  const [otpChallengeId, setOtpChallengeId] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState('');
  const [devOtpHint, setDevOtpHint] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await loginAccount({ email, password });
      setAuthToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed');
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await registerAccount({
        email,
        password,
        full_name: fullName,
        phone: phone.trim() || undefined,
      });
      setAuthToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  const handleRequestOtp = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await requestOtp({ target: otpTarget, full_name: fullName.trim() || undefined });
      setOtpChallengeId(res.challenge_id);
      setDevOtpHint(res.dev_otp_hint ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send OTP');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: FormEvent) => {
    e.preventDefault();
    if (!otpChallengeId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await verifyOtp({
        challenge_id: otpChallengeId,
        target: otpTarget,
        otp_code: otpCode,
        full_name: fullName.trim() || undefined,
      });
      setAuthToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OTP verification failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Account sign in"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <UserCheck className="h-5 w-5 text-teal-600" aria-hidden="true" />
            <span>HealthSense Account</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close sign in"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs text-slate-600 dark:text-slate-400">
          Sign in to save encrypted medical records, family caregiver profiles, and emergency
          contacts. Or continue as a Guest without storing personal data.
        </p>

        <div className="grid grid-cols-3 gap-1.5 rounded-xl bg-slate-100 p-1 text-xs font-medium dark:bg-slate-800">
          <button
            type="button"
            onClick={() => {
              setTab('login');
              setError(null);
            }}
            className={`rounded-lg py-1.5 transition ${
              tab === 'login'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setTab('register');
              setError(null);
            }}
            className={`rounded-lg py-1.5 transition ${
              tab === 'register'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            Create Account
          </button>
          <button
            type="button"
            onClick={() => {
              setTab('otp');
              setError(null);
            }}
            className={`rounded-lg py-1.5 transition ${
              tab === 'otp'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            Phone / OTP
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        {tab === 'login' && (
          <form onSubmit={handleLogin} className="space-y-3 text-xs">
            <input
              type="email"
              required
              placeholder="Email address"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <input
              type="password"
              required
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
            >
              <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
              {loading ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        )}

        {tab === 'register' && (
          <form onSubmit={handleRegister} className="space-y-3 text-xs">
            <input
              type="text"
              required
              placeholder="Full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <input
              type="email"
              required
              placeholder="Email address"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <input
              type="tel"
              placeholder="Phone (optional, e.g. +919876543210)"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <input
              type="password"
              required
              minLength={8}
              placeholder="Password (min 8 characters)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-teal-600 px-4 py-2.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
            >
              {loading ? 'Creating account...' : 'Create Encrypted Account'}
            </button>
          </form>
        )}

        {tab === 'otp' && (
          <form
            onSubmit={otpChallengeId ? handleVerifyOtp : handleRequestOtp}
            className="space-y-3 text-xs"
          >
            <input
              type="text"
              required
              placeholder="Phone (+919876543210) or Email"
              value={otpTarget}
              onChange={(e) => setOtpTarget(e.target.value)}
              disabled={Boolean(otpChallengeId)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            {!otpChallengeId ? (
              <>
                <input
                  type="text"
                  placeholder="Your name (if new user)"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                  {loading ? 'Sending OTP...' : 'Send One-Time Passcode'}
                </button>
              </>
            ) : (
              <>
                {devOtpHint && (
                  <div className="rounded-lg bg-teal-50 px-3 py-2 text-teal-900 dark:bg-teal-950/40 dark:text-teal-200">
                    Dev Mock OTP: <strong>{devOtpHint}</strong>
                  </div>
                )}
                <input
                  type="text"
                  required
                  placeholder="Enter 6-digit OTP"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setOtpChallengeId(null);
                      setOtpCode('');
                      setDevOtpHint(null);
                    }}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-slate-700 dark:border-slate-700 dark:text-slate-200"
                  >
                    Change
                  </button>
                  <button
                    type="submit"
                    disabled={loading}
                    className="flex-1 rounded-xl bg-teal-600 px-4 py-2.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                  >
                    {loading ? 'Verifying...' : 'Verify OTP & Sign In'}
                  </button>
                </div>
              </>
            )}
          </form>
        )}

        <div className="border-t border-slate-200 pt-3 dark:border-slate-800">
          <button
            type="button"
            onClick={onContinueAsGuest}
            className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-slate-50 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-indigo-500" aria-hidden="true" />
            Continue as Guest (Zero-Storage Privacy Mode)
          </button>
        </div>
      </div>
    </div>
  );
}
