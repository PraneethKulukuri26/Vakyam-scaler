import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Globe2,
  Loader2,
  Sparkles,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import {
  ENVIRONMENT_OPTIONS,
  LANGUAGE_OPTIONS,
  OUTPUT_GOAL_OPTIONS,
  SPEAKING_STYLE_OPTIONS,
  WORK_DOMAIN_OPTIONS,
} from "../data/onboardingQuestions";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../services/authApi";
import type {
  EnvironmentId,
  LanguageCode,
  OutputGoalId,
  SpeakingStyleId,
  VoiceProfileDictionary,
  WorkDomainId,
} from "../types/auth";

export function OnboardingPage() {
  const { user, isRestoring, saveDictionary } = useAuth();
  const navigate = useNavigate();

  const existing = user?.dictionary;
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [primaryLanguage, setPrimaryLanguage] = useState<LanguageCode>(
    existing?.primary_language ?? "te",
  );
  const [secondaryLanguages, setSecondaryLanguages] = useState<LanguageCode[]>(
    existing?.secondary_languages ?? ["en"],
  );
  const [speakingStyle, setSpeakingStyle] = useState<SpeakingStyleId>(
    existing?.speaking_style ?? "everyday_codemix",
  );
  const [speakingEnvironments, setSpeakingEnvironments] = useState<EnvironmentId[]>(
    existing?.speaking_environments?.length
      ? existing.speaking_environments
      : ["shop_floor_counter"],
  );
  const [workDomain, setWorkDomain] = useState<WorkDomainId>(
    existing?.work_domain ?? "retail_shop",
  );
  const [outputGoal, setOutputGoal] = useState<OutputGoalId>(
    existing?.preferred_output_goal ?? "clean_notes",
  );
  const [termsInput, setTermsInput] = useState(existing?.frequent_terms.join(", ") ?? "");
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (!isRestoring && !user) {
      navigate("/login", { replace: true });
    }
  }, [user, isRestoring, navigate]);

  useEffect(() => {
    if (user) {
      setDisplayName(user.display_name);
      if (user.dictionary) {
        setPrimaryLanguage(user.dictionary.primary_language);
        setSecondaryLanguages(user.dictionary.secondary_languages);
        setSpeakingStyle(user.dictionary.speaking_style);
        setSpeakingEnvironments(
          user.dictionary.speaking_environments.length
            ? user.dictionary.speaking_environments
            : ["shop_floor_counter"],
        );
        setWorkDomain(user.dictionary.work_domain);
        setOutputGoal(user.dictionary.preferred_output_goal);
        setTermsInput(user.dictionary.frequent_terms.join(", "));
      }
    }
  }, [user]);

  if (isRestoring || !user) return null;

  const toggleSecondary = (code: LanguageCode) => {
    if (code === primaryLanguage) return;
    setSecondaryLanguages((prev) =>
      prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code],
    );
  };

  const toggleEnvironment = (envId: EnvironmentId) => {
    setSpeakingEnvironments((prev) =>
      prev.includes(envId)
        ? prev.length > 1
          ? prev.filter((item) => item !== envId)
          : prev
        : [...prev, envId],
    );
  };

  const handleSelectPrimary = (code: LanguageCode) => {
    setPrimaryLanguage(code);
    setSecondaryLanguages((prev) => prev.filter((item) => item !== code));
  };

  const handleComplete = async () => {
    setErrorMsg("");
    setIsSaving(true);
    const frequentTerms = termsInput
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    const dictionary: VoiceProfileDictionary = {
      primary_language: primaryLanguage,
      secondary_languages: secondaryLanguages,
      speaking_style: speakingStyle,
      work_domain: workDomain,
      preferred_output_goal: outputGoal,
      speaking_environments: speakingEnvironments,
      frequent_terms: frequentTerms,
      updated_at: new Date().toISOString(),
    };

    try {
      await saveDictionary(dictionary, displayName);
      navigate("/workspace", { replace: true });
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.message : "Could not save your preferences. Please retry.",
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <main className="bg-earth-50 py-12 sm:py-16">
      <Container className="max-w-3xl">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <Badge tone="indigo">
              {user.onboarding_completed ? "Voice Settings" : "Personalize Vakyam"} · Step {step} of 3
            </Badge>
            <h1 className="mt-2 text-2xl font-bold text-earth-900 sm:text-3xl">
              {user.onboarding_completed
                ? "Your Voice Profile & Settings"
                : "Tell us how you naturally speak & work"}
            </h1>
            <p className="mt-1 text-sm text-earth-500">
              {user.onboarding_completed
                ? "Review or update your language, speaking style, and work context anytime."
                : "Personalize how Vakyam understands your everyday voice and context."}
            </p>
          </div>
        </div>

        <div className="mb-6 grid grid-cols-3 gap-2">
          {[1, 2, 3].map((idx) => (
            <div
              key={idx}
              className={`h-1.5 rounded-full transition-colors ${
 idx <= step ? "bg-brand-600" : "bg-earth-200"
              }`}
            />
          ))}
        </div>

        <div className="rounded-2xl border border-earth-200 bg-white p-6 sm:p-8">
          {step === 1 && (
            <div className="space-y-6">
              <div>
                <div className="flex items-center gap-2 text-sm font-semibold text-earth-900">
                  <Globe2 className="h-4 w-4 text-brand-600" />
                  <span>1. Which language do you speak most often?</span>
                </div>
                <p className="mt-1 text-xs text-earth-500">
                  Choose your primary everyday spoken language.
                </p>

                <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  {LANGUAGE_OPTIONS.map((lang) => {
                    const selected = primaryLanguage === lang.id;
                    return (
                      <button
                        key={lang.id}
                        type="button"
                        onClick={() => handleSelectPrimary(lang.id)}
                        className={`flex flex-col items-start rounded-xl border px-3.5 py-2.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${
 selected
                            ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                            : "border-earth-200 bg-earth-50 hover:border-brand-200 hover:bg-white"
                        }`}
                      >
                        <span className="indic-script text-base font-semibold text-earth-900">
                          {lang.nativeLabel}
                        </span>
                        <span className="text-xs text-earth-500">{lang.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="border-t border-earth-200 pt-5">
                <p className="text-sm font-semibold text-earth-900">
                  2. Any secondary languages you also use?{" "}
                  <span className="text-xs font-normal text-earth-500">(optional)</span>
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {LANGUAGE_OPTIONS.filter((l) => l.id !== primaryLanguage).map((lang) => {
                    const selected = secondaryLanguages.includes(lang.id);
                    return (
                      <button
                        key={lang.id}
                        type="button"
                        onClick={() => toggleSecondary(lang.id)}
                        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-all ${
 selected
                            ? "border-brand-600 bg-brand-600 text-white"
                            : "border-earth-200 bg-white text-earth-500 hover:border-brand-200 hover:text-earth-900"
                        }`}
                      >
                        {selected && <Check className="h-3 w-3" />}
                        <span>{lang.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-6">
              <div>
                <p className="text-sm font-semibold text-earth-900">
                  3. How do you usually speak when working?
                </p>
                <div className="mt-3 space-y-2.5">
                  {SPEAKING_STYLE_OPTIONS.map((opt) => {
                    const selected = speakingStyle === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setSpeakingStyle(opt.id)}
                        className={`w-full rounded-xl border p-3.5 text-left transition-all ${
 selected
                            ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                            : "border-earth-200 bg-earth-50 hover:border-brand-200 hover:bg-white"
                        }`}
                      >
                        <p className="text-sm font-semibold text-earth-900">{opt.label}</p>
                        <p className="mt-0.5 text-xs text-earth-500">{opt.hint}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="border-t border-earth-200 pt-5">
                <p className="text-sm font-semibold text-earth-900">
                  4. Where will you use voice most often?{" "}
                  <span className="text-xs font-normal text-earth-500">
                    (select all that apply)
                  </span>
                </p>
                <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {ENVIRONMENT_OPTIONS.map((env) => {
                    const selected = speakingEnvironments.includes(env.id);
                    return (
                      <button
                        key={env.id}
                        type="button"
                        aria-pressed={selected}
                        onClick={() => toggleEnvironment(env.id)}
                        className={`flex items-center justify-between gap-2 rounded-xl border px-3.5 py-3 text-left text-sm font-medium transition-all ${
 selected
                            ? "border-brand-600 bg-brand-50/50 text-brand-900 ring-1 ring-brand-600"
                            : "border-earth-200 bg-earth-50 text-earth-900 hover:border-brand-200 hover:bg-white"
                        }`}
                      >
                        <span>{env.label}</span>
                        <span
                          className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
 selected
                              ? "border-brand-600 bg-brand-600 text-white"
                              : "border-earth-300 bg-white"
                          }`}
                        >
                          {selected && <Check className="h-3 w-3" />}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-6">
              <div>
                <p className="text-sm font-semibold text-earth-900">
                  5. Which area best matches your everyday work?
                </p>
                <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {WORK_DOMAIN_OPTIONS.map((dom) => {
                    const selected = workDomain === dom.id;
                    return (
                      <button
                        key={dom.id}
                        type="button"
                        onClick={() => setWorkDomain(dom.id)}
                        className={`rounded-xl border p-3 text-left transition-all ${
 selected
                            ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                            : "border-earth-200 bg-earth-50 hover:border-brand-200 hover:bg-white"
                        }`}
                      >
                        <p className="text-sm font-semibold text-earth-900">{dom.label}</p>
                        <p className="mt-0.5 text-xs text-earth-500">{dom.description}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="border-t border-earth-200 pt-5">
                <p className="text-sm font-semibold text-earth-900">
                  6. What should Vakyam help with first?
                </p>
                <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {OUTPUT_GOAL_OPTIONS.map((goal) => {
                    const selected = outputGoal === goal.id;
                    return (
                      <button
                        key={goal.id}
                        type="button"
                        onClick={() => setOutputGoal(goal.id)}
                        className={`rounded-xl border p-3 text-left transition-all ${
 selected
                            ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                            : "border-earth-200 bg-earth-50 hover:border-brand-200 hover:bg-white"
                        }`}
                      >
                        <p className="text-sm font-semibold text-earth-900">{goal.label}</p>
                        <p className="mt-0.5 text-xs text-earth-500">{goal.hint}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 border-t border-earth-200 pt-5 sm:grid-cols-2">
                <div>
                  <label htmlFor="onb-name" className="block text-xs font-semibold text-earth-900">
                    Display name
                  </label>
                  <input
                    id="onb-name"
                    type="text"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Your name"
                    className="mt-1.5 w-full rounded-xl border border-earth-200 bg-earth-50 px-3 py-2 text-sm text-earth-900 focus:border-brand-600 focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="onb-terms" className="block text-xs font-semibold text-earth-900">
                    Common names or places you say often{" "}
                    <span className="font-normal text-earth-500">(optional)</span>
                  </label>
                  <input
                    id="onb-terms"
                    type="text"
                    value={termsInput}
                    onChange={(e) => setTermsInput(e.target.value)}
                    placeholder="e.g. Vijayawada, Ravi, Kirana"
                    className="mt-1.5 w-full rounded-xl border border-earth-200 bg-earth-50 px-3 py-2 text-sm text-earth-900 focus:border-brand-600 focus:bg-white focus:outline-none"
                  />
                </div>
              </div>
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              className="mt-5 flex items-start gap-2 rounded-xl border border-sindoor-200 bg-sindoor-50 px-3.5 py-2.5 text-xs font-medium text-sindoor-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-earth-200 pt-5">
            {step > 1 ? (
              <Button
                variant="secondary"
                disabled={isSaving}
                onClick={() => setStep((step - 1) as 1 | 2)}
              >
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-xs text-earth-500">
                <Sparkles className="h-3.5 w-3.5 text-brand-600" />
                You can update these answers anytime.
              </span>
            )}

            {step < 3 ? (
              <Button onClick={() => setStep((step + 1) as 2 | 3)}>
                Next step
                <ArrowRight className="h-4 w-4" />
              </Button>
            ) : (
              <Button onClick={handleComplete} disabled={isSaving}>
                {isSaving ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Saving to your profile...
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-4 w-4" />
                    Save Preferences &amp; Continue
                  </>
                )}
              </Button>
            )}
          </div>
        </div>
      </Container>
    </main>
  );
}
