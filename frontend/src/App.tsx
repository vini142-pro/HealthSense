import { useEffect, useState } from 'react';
import {
  createProfile,
  deleteProfile,
  fetchCurrentUser,
  getAuthToken,
  listProfiles,
  setAuthToken,
  startTriage,
  submitFollowUpAnswers,
} from './api/client';
import { AuthModal } from './components/AuthModal';
import { DoctorDashboardModal } from './components/DoctorDashboardModal';
import { DoctorDirectoryModal } from './components/DoctorDirectoryModal';
import { EmergencyScreen } from './components/EmergencyScreen';
import { FollowUpCards } from './components/FollowUpCards';
import { LandingPage } from './components/LandingPage';
import { Layout } from './components/Layout';
import { PrivacyCenterModal } from './components/PrivacyCenterModal';
import { ProfileManagerModal } from './components/ProfileManagerModal';
import { ResultView } from './components/ResultView';
import { SymptomChatInput } from './components/SymptomChatInput';
import { VoiceAssistantModal } from './components/VoiceAssistantModal';
import { checkOfflineRedFlags } from './data/offlineRedFlags';
import { EvalDashboardPage } from './pages/EvalDashboardPage';
import type {
  EphemeralContext,
  ExtractedSymptoms,
  FamilyProfile,
  FollowUpQuestion,
  MedicalProfile,
  NormalizedMapping,
  RedFlagResult,
  TriageResult,
  UserAccount,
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

  const [currentUser, setCurrentUser] = useState<UserAccount | null>(null);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [showPrivacyCenter, setShowPrivacyCenter] = useState(false);
  const [showDoctorsModal, setShowDoctorsModal] = useState(false);
  const [showDoctorPortal, setShowDoctorPortal] = useState(false);
  const [showVoiceAssistant, setShowVoiceAssistant] = useState(false);

  const [profiles, setProfiles] = useState<FamilyProfile[]>([]);
  const [selectedProfile, setSelectedProfile] = useState<FamilyProfile | null>(null);
  const [selectedMedicalProfile, setSelectedMedicalProfile] = useState<MedicalProfile | null>(null);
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
    const token = getAuthToken();
    if (!token || isOffline) return;
    fetchCurrentUser()
      .then(setCurrentUser)
      .catch(() => {
        setAuthToken(null);
        setCurrentUser(null);
      });
  }, [isOffline]);

  useEffect(() => {
    if (!privacyMode && !isOffline) {
      listProfiles().then(setProfiles).catch(() => undefined);
    }
  }, [privacyMode, isOffline, currentUser]);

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

  const handleLogout = () => {
    setAuthToken(null);
    setCurrentUser(null);
    setSelectedProfile(null);
    setSelectedMedicalProfile(null);
    setProfiles([]);
  };

  const handleStartTriage = async (
    symptomText: string,
    bodyPart: string | null,
    confirmedContext?: { age: number | null; conditions: string[] },
  ) => {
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

    const effectiveProfile: FamilyProfile | null = selectedProfile
      ? {
          ...selectedProfile,
          age: confirmedContext ? confirmedContext.age : selectedProfile.age,
          existing_conditions: confirmedContext
            ? confirmedContext.conditions
            : Array.from(
                new Set([
                  ...selectedProfile.existing_conditions,
                  ...(selectedMedicalProfile?.chronic_conditions ?? []),
                ]),
              ),
        }
      : null;

    try {
      const response = await startTriage(symptomText, emergencyNumber, bodyPart, {
        privacyMode,
        profile: effectiveProfile,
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

      if (
        response.status === 'emergency' ||
        response.result?.is_emergency ||
        response.result?.urgency === 'urgent_care_now'
      ) {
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
      if (
        (response.status === 'emergency' && response.red_flag) ||
        response.result?.is_emergency ||
        response.result?.urgency === 'urgent_care_now'
      ) {
        setRedFlag(
          response.red_flag ?? {
            is_emergency: true,
            matched_rules: [],
            message: response.result?.urgency_label || 'Urgent medical evaluation recommended.',
          },
        );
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
      setSelectedMedicalProfile(null);
      return;
    }
    const created = await createProfile(payload);
    setProfiles((prev) => [...prev, created]);
    setSelectedProfile(created);
    setSelectedMedicalProfile(null);
  };

  const handleDeleteProfile = async (profileId: string) => {
    if (!privacyMode && !profileId.startsWith('local-')) {
      await deleteProfile(profileId);
    }
    setProfiles((prev) => prev.filter((p) => p.id !== profileId));
    if (selectedProfile?.id === profileId) {
      setSelectedProfile(null);
      setSelectedMedicalProfile(null);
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
      currentUser={currentUser}
      onOpenAuth={() => setShowAuthModal(true)}
      onLogout={handleLogout}
      onOpenPrivacyCenter={() => setShowPrivacyCenter(true)}
      onOpenDoctors={() => setShowDoctorsModal(true)}
      onOpenDoctorPortal={() => setShowDoctorPortal(true)}
      onOpenVoiceAssistant={() => setShowVoiceAssistant(true)}
      selectedProfile={selectedProfile}
      onOpenProfiles={() => setShowProfilesModal(true)}
      onOpenEvals={() => setStep('evals')}
      onGoHome={() => resetFlow('landing')}
    >
      {step === 'landing' && (
        <LandingPage
          emergencyNumber={emergencyNumber}
          onStartCheck={() => resetFlow('input')}
          onOpenVoiceAssistant={() => setShowVoiceAssistant(true)}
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
            selectedMedicalProfile={selectedMedicalProfile}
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
          sessionId={sessionId}
          selectedProfile={selectedProfile}
          onViewSummary={() => setStep('result')}
          onStartOver={() => resetFlow('input')}
        />
      )}

      {step === 'result' && result && (
        <ResultView
          result={result}
          privacyMode={privacyMode}
          onOpenDoctors={() => setShowDoctorsModal(true)}
          onStartOver={() => resetFlow('input')}
        />
      )}

      {step === 'evals' && (
        <EvalDashboardPage onBackToTriage={() => resetFlow('landing')} />
      )}

      {showProfilesModal && (
        <ProfileManagerModal
          currentUser={currentUser}
          profiles={profiles}
          selectedProfileId={selectedProfile?.id ?? null}
          privacyMode={privacyMode}
          onSelectProfile={(profile, med) => {
            setSelectedProfile(profile);
            setSelectedMedicalProfile(med ?? null);
            setShowProfilesModal(false);
          }}
          onMedicalUpdated={(med) => setSelectedMedicalProfile(med)}
          onCreateProfile={handleCreateProfile}
          onDeleteProfile={handleDeleteProfile}
          onOpenAuth={() => {
            setShowProfilesModal(false);
            setShowAuthModal(true);
          }}
          onClose={() => setShowProfilesModal(false)}
        />
      )}

      {showAuthModal && (
        <AuthModal
          onAuthenticated={(user) => {
            setCurrentUser(user);
            setPrivacyMode(false);
            setShowAuthModal(false);
          }}
          onContinueAsGuest={() => {
            setPrivacyMode(true);
            handleLogout();
            setShowAuthModal(false);
          }}
          onClose={() => setShowAuthModal(false)}
        />
      )}

      {showPrivacyCenter && (
        <PrivacyCenterModal
          currentUser={currentUser}
          onAccountDeleted={() => {
            handleLogout();
            setShowPrivacyCenter(false);
          }}
          onClose={() => setShowPrivacyCenter(false)}
        />
      )}

      {showDoctorsModal && (
        <DoctorDirectoryModal
          currentUser={currentUser}
          selectedProfile={selectedProfile}
          triageResult={result}
          sessionId={sessionId}
          onClose={() => setShowDoctorsModal(false)}
        />
      )}

      {showDoctorPortal && (
        <DoctorDashboardModal onClose={() => setShowDoctorPortal(false)} />
      )}

      {showVoiceAssistant && (
        <VoiceAssistantModal
          emergencyNumber={emergencyNumber}
          selectedProfile={selectedProfile}
          onEmergencyTriggered={(rf, triageRes) => {
            setShowVoiceAssistant(false);
            setRedFlag(rf);
            setResult(triageRes);
            setStep('emergency');
          }}
          onClose={() => setShowVoiceAssistant(false)}
        />
      )}
    </Layout>
  );
}

export default App;
