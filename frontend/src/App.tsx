import { useEffect, useState } from 'react';
import {
  createProfile,
  deleteProfile,
  listProfiles,
  startTriage,
  submitFollowUpAnswers,
} from './api/client';
import { EmergencyScreen } from './components/EmergencyScreen';
import { FollowUpCards } from './components/FollowUpCards';
import { LandingPage } from './components/LandingPage';
import { Layout } from './components/Layout';
import { ProfileManagerModal } from './components/ProfileManagerModal';
import { ResultView } from './components/ResultView';
import { SymptomChatInput } from './components/SymptomChatInput';
import { checkOfflineRedFlags } from './data/offlineRedFlags';
import { EvalDashboardPage } from './pages/EvalDashboardPage';
import type {
  EphemeralContext,
  ExtractedSymptoms,
  FamilyProfile,
  FollowUpQuestion,
  NormalizedMapping,
  RedFlagResult,
  TriageResult,
} from './types/triage';

type ScreenStep = 'landing' | 'input' | 'followup' | 'emergency' | 'result' | 'evals';

export function App() {
  const [darkMode, setDarkMode] = useState(false);
  const [privacyMode, setPrivacyMode] = useState(false);
  const [isOffline, setIsOffline] = useState(
    typeof navigator !== 'undefined' ? !navigator.onLine : false,
  );
  const [emergencyNumber, setEmergencyNumber] = useState('112 / 911');
  const [step, setStep] = useState<ScreenStep>('landing');

  const [profiles, setProfiles] = useState<FamilyProfile[]>([]);
  const [selectedProfile, setSelectedProfile] = useState<FamilyProfile | null>(null);
  const [showProfilesModal, setShowProfilesModal] = useState(false);

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [ephemeralContext, setEphemeralContext] = useState<EphemeralContext | null>(null);
  const [extracted, setExtracted] = useState<ExtractedSymptoms | null>(null);
  const [normalizedMappings, setNormalizedMappings] = useState<NormalizedMapping[]>([]);
  const [questions, setQuestions] = useState<FollowUpQuestion[]>([]);
  const [redFlag, setRedFlag] = useState<RedFlagResult | null>(null);
  const [result, setResult] = useState<TriageResult | null>(null);
  const [offlineNote, setOfflineNote] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
  }, [darkMode]);

  useEffect(() => {
    const goOnline = () => setIsOffline(false);
    const goOffline = () => setIsOffline(true);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
    };
  }, []);

  useEffect(() => {
    if (!privacyMode && !isOffline) {
      listProfiles().then(setProfiles).catch(() => undefined);
    }
  }, [privacyMode, isOffline]);

  const resetFlow = (targetStep: ScreenStep = 'landing') => {
    setSessionId(null);
    setEphemeralContext(null);
    setExtracted(null);
    setNormalizedMappings([]);
    setQuestions([]);
    setRedFlag(null);
    setResult(null);
    setOfflineNote(null);
    setError(null);
    setStep(targetStep);
  };

  const handleStartTriage = async (symptomText: string, bodyPart: string | null) => {
    setLoading(true);
    setError(null);
    setOfflineNote(null);

    if (isOffline) {
      const offlineFlag = checkOfflineRedFlags(
        bodyPart ? `${symptomText} (${bodyPart})` : symptomText,
        emergencyNumber,
      );
      setRedFlag(offlineFlag);
      setLoading(false);
      if (offlineFlag.is_emergency) {
        setStep('emergency');
      } else {
        setOfflineNote(offlineFlag.message);
      }
      return;
    }

    try {
      const response = await startTriage(symptomText, emergencyNumber, bodyPart, {
        privacyMode,
        profile: selectedProfile,
      });
      setSessionId(response.session_id);
      setExtracted(response.extracted_symptoms);
      setNormalizedMappings(response.normalized_mappings ?? []);
      setRedFlag(response.red_flag);

      if (response.extracted_symptoms) {
        setEphemeralContext({
          initial_text: symptomText,
          extracted_symptoms: response.extracted_symptoms,
          emergency_number: response.emergency_number,
        });
      }

      if (response.status === 'emergency') {
        setResult(response.result);
        setStep('emergency');
      } else if (response.status === 'completed' && response.result) {
        setResult(response.result);
        setStep('result');
      } else {
        setQuestions(response.follow_up_questions);
        setStep('followup');
      }
    } catch (err) {
      // Offline-lite resilience: if network fails, still run client-side red-flag check
      const offlineFlag = checkOfflineRedFlags(symptomText, emergencyNumber);
      if (offlineFlag.is_emergency) {
        setRedFlag(offlineFlag);
        setStep('emergency');
      } else {
        setError(err instanceof Error ? err.message : 'Unable to process symptoms right now.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitAnswers = async (answers: Record<string, string>) => {
    if (!sessionId) return;
    setLoading(true);
    setError(null);
    try {
      const response = await submitFollowUpAnswers(sessionId, answers, {
        privacyMode,
        ephemeralContext: privacyMode ? ephemeralContext : null,
      });
      if (response.status === 'emergency' && response.red_flag) {
        setRedFlag(response.red_flag);
        setResult(response.result);
        setStep('emergency');
      } else if (response.status === 'needs_followup') {
        setQuestions(response.follow_up_questions);
      } else if (response.result) {
        setResult(response.result);
        setStep('result');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to evaluate answers right now.');
    } finally {
      setLoading(false);
    }
  };

  const handleCreateProfile = async (payload: {
    label: string;
    relationship_type: FamilyProfile['relationship_type'];
    age: number | null;
    existing_conditions: string[];
    allergies: string[];
  }) => {
    if (privacyMode) {
      const localProfile: FamilyProfile = {
        id: `local-${Date.now()}`,
        ...payload,
      };
      setProfiles((prev) => [...prev, localProfile]);
      setSelectedProfile(localProfile);
      return;
    }
    const created = await createProfile(payload);
    setProfiles((prev) => [...prev, created]);
    setSelectedProfile(created);
  };

  const handleDeleteProfile = async (profileId: string) => {
    if (!privacyMode && !profileId.startsWith('local-')) {
      await deleteProfile(profileId);
    }
    setProfiles((prev) => prev.filter((p) => p.id !== profileId));
    if (selectedProfile?.id === profileId) {
      setSelectedProfile(null);
    }
  };

  return (
    <Layout
      darkMode={darkMode}
      onToggleDarkMode={() => setDarkMode((prev) => !prev)}
      privacyMode={privacyMode}
      onTogglePrivacyMode={() => setPrivacyMode((prev) => !prev)}
      isOffline={isOffline}
      emergencyNumber={emergencyNumber}
      onChangeEmergencyNumber={setEmergencyNumber}
      selectedProfile={selectedProfile}
      onOpenProfiles={() => setShowProfilesModal(true)}
      onOpenEvals={() => setStep('evals')}
      onGoHome={() => resetFlow('landing')}
    >
      {step === 'landing' && (
        <LandingPage
          emergencyNumber={emergencyNumber}
          onStartCheck={() => resetFlow('input')}
        />
      )}

      {step === 'input' && (
        <div className="space-y-4">
          {offlineNote && (
            <div
              role="status"
              className="mx-auto max-w-2xl rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
            >
              {offlineNote}
            </div>
          )}
          <SymptomChatInput
            emergencyNumber={emergencyNumber}
            selectedProfile={selectedProfile}
            loading={loading}
            error={error}
            onSubmit={handleStartTriage}
          />
        </div>
      )}

      {step === 'followup' && (
        <FollowUpCards
          questions={questions}
          extracted={extracted}
          normalizedMappings={normalizedMappings}
          loading={loading}
          error={error}
          onSubmitAnswers={handleSubmitAnswers}
        />
      )}

      {step === 'emergency' && redFlag && (
        <EmergencyScreen
          redFlag={redFlag}
          result={result}
          emergencyNumber={emergencyNumber}
          onStartOver={() => resetFlow('input')}
        />
      )}

      {step === 'result' && result && (
        <ResultView
          result={result}
          privacyMode={privacyMode}
          onStartOver={() => resetFlow('input')}
        />
      )}

      {step === 'evals' && (
        <EvalDashboardPage onBackToTriage={() => resetFlow('landing')} />
      )}

      {showProfilesModal && (
        <ProfileManagerModal
          profiles={profiles}
          selectedProfileId={selectedProfile?.id ?? null}
          privacyMode={privacyMode}
          onSelectProfile={(profile) => {
            setSelectedProfile(profile);
            setShowProfilesModal(false);
          }}
          onCreateProfile={handleCreateProfile}
          onDeleteProfile={handleDeleteProfile}
          onClose={() => setShowProfilesModal(false)}
        />
      )}
    </Layout>
  );
}

export default App;
