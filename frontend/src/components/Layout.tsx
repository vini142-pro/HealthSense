import type { ReactNode } from 'react';
import {
  BarChart3,
  HeartPulse,
  Lock,
  LogOut,
  Mic,
  Moon,
  PhoneCall,
  Shield,
  Stethoscope,
  Sun,
  UserCheck,
  Users,
  WifiOff,
} from 'lucide-react';
import type { FamilyProfile, UserAccount } from '../types/triage';

interface LayoutProps {
  children: ReactNode;
  darkMode: boolean;
  onToggleDarkMode: () => void;
  privacyMode: boolean;
  onTogglePrivacyMode: () => void;
  isOffline: boolean;
  emergencyNumber: string;
  onChangeEmergencyNumber: (value: string) => void;
  currentUser?: UserAccount | null;
  onOpenAuth?: () => void;
  onLogout?: () => void;
  onOpenPrivacyCenter?: () => void;
  onOpenDoctors?: () => void;
  onOpenDoctorPortal?: () => void;
  onOpenVoiceAssistant?: () => void;
  selectedProfile: FamilyProfile | null;
  onOpenProfiles: () => void;
  onOpenEvals: () => void;
  onGoHome: () => void;
}

const EMERGENCY_PRESETS = [
  { label: 'Global (112 / 911)', value: '112 / 911' },
  { label: 'India (112 / 108)', value: '112 / 108' },
  { label: 'US / Canada (911)', value: '911' },
  { label: 'UK (999 / 111)', value: '999' },
  { label: 'EU (112)', value: '112' },
];

export function Layout({
  children,
  darkMode,
  onToggleDarkMode,
  privacyMode,
  onTogglePrivacyMode,
  isOffline,
  emergencyNumber,
  onChangeEmergencyNumber,
  currentUser,
  onOpenAuth,
  onLogout,
  onOpenPrivacyCenter,
  onOpenDoctors,
  onOpenDoctorPortal,
  onOpenVoiceAssistant,
  selectedProfile,
  onOpenProfiles,
  onOpenEvals,
  onGoHome,
}: LayoutProps) {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 transition-colors">
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/85">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <button
            type="button"
            onClick={onGoHome}
            className="flex items-center gap-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 rounded-lg p-1"
            aria-label="HealthSense home"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-600 text-white shadow-sm">
              <HeartPulse className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="block text-base font-bold tracking-tight">HealthSense</span>
              <span className="block text-[11px] text-slate-500 dark:text-slate-400">
                Symptom Triage Assistant
              </span>
            </div>
          </button>

          <div className="flex flex-wrap items-center gap-2">
            {isOffline && (
              <span className="inline-flex items-center gap-1 rounded-lg bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
                Offline-Lite
              </span>
            )}

            <button
              type="button"
              onClick={onOpenEvals}
              aria-label="Open evaluation dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <BarChart3 className="h-3.5 w-3.5 text-indigo-500" aria-hidden="true" />
              <span className="hidden sm:inline">Evals</span>
            </button>

            <button
              type="button"
              onClick={onOpenProfiles}
              aria-label="Manage family profiles"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <Users className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
              <span className="hidden sm:inline">
                {selectedProfile ? selectedProfile.label : 'Profiles'}
              </span>
            </button>

            {onOpenVoiceAssistant && (
              <button
                type="button"
                onClick={onOpenVoiceAssistant}
                aria-label="Talk to Sehat Saathi voice assistant"
                className="inline-flex items-center gap-1.5 rounded-lg border border-teal-500 bg-teal-50 px-2.5 py-1.5 text-xs font-semibold text-teal-800 hover:bg-teal-100 dark:bg-teal-950/50 dark:text-teal-200"
              >
                <Mic className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                <span className="hidden sm:inline">Sehat Saathi</span>
              </button>
            )}

            {onOpenDoctors && (
              <button
                type="button"
                onClick={onOpenDoctors}
                aria-label="Find doctors and book appointments"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <Stethoscope className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                <span className="hidden sm:inline">Doctors</span>
              </button>
            )}

            {onOpenDoctorPortal && (
              <button
                type="button"
                onClick={onOpenDoctorPortal}
                aria-label="Open doctor dashboard"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <span className="hidden lg:inline">Doctor Portal</span>
                <span className="lg:hidden">MD</span>
              </button>
            )}

            {onOpenPrivacyCenter && (
              <button
                type="button"
                onClick={onOpenPrivacyCenter}
                aria-label="Privacy policy and DPDP controls"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <Shield className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                <span className="hidden lg:inline">DPDP Policy</span>
              </button>
            )}

            {onOpenAuth && (
              currentUser ? (
                <div className="inline-flex items-center gap-1 rounded-lg border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-900 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-200">
                  <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline max-w-[90px] truncate">{currentUser.full_name}</span>
                  {onLogout && (
                    <button
                      type="button"
                      onClick={onLogout}
                      aria-label="Sign out"
                      className="ml-1 rounded p-0.5 text-teal-700 hover:bg-teal-100 dark:text-teal-300 dark:hover:bg-teal-900"
                    >
                      <LogOut className="h-3 w-3" />
                    </button>
                  )}
                </div>
              ) : (
                <button
                  type="button"
                  onClick={onOpenAuth}
                  aria-label="Sign in or create account"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-teal-600 bg-teal-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-teal-700"
                >
                  <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">Sign In</span>
                </button>
              )
            )}

            <button
              type="button"
              onClick={onTogglePrivacyMode}
              aria-pressed={privacyMode}
              aria-label="Toggle Privacy Mode (no storage)"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                privacyMode
                  ? 'border-indigo-500 bg-indigo-600 text-white'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
              }`}
            >
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{privacyMode ? 'Privacy On' : 'Privacy'}</span>
            </button>

            <label className="hidden md:flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800">
              <PhoneCall className="h-3.5 w-3.5 text-rose-500" aria-hidden="true" />
              <span className="sr-only">Emergency number</span>
              <select
                aria-label="Emergency number region"
                value={emergencyNumber}
                onChange={(e) => onChangeEmergencyNumber(e.target.value)}
                className="bg-transparent font-medium text-slate-700 focus:outline-none dark:text-slate-200"
              >
                {EMERGENCY_PRESETS.map((preset) => (
                  <option key={preset.value} value={preset.value} className="dark:bg-slate-900">
                    {preset.label}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={onToggleDarkMode}
              aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:py-8">{children}</main>

      <footer className="border-t border-slate-200/80 bg-white/70 py-4 text-center text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-400">
        <div className="mx-auto max-w-5xl px-4">
          HealthSense is an educational triage assistant — not a medical diagnosis or prescription tool.
          Emergency number configured: <strong>{emergencyNumber}</strong>
          {privacyMode ? ' • Privacy Mode active (zero server storage).' : '.'}
        </div>
      </footer>
    </div>
  );
}
