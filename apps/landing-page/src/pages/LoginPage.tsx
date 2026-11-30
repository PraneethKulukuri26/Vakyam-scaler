import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  PlayCircle,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { VakyamLogo } from "../components/illustrations/VakyamLogo";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../services/authApi";

type StepMode = "identify" | "login" | "register";

// Seeded on first start by the `demo-seed` service (services/voice-engine/voice_engine/demo_seed.py).
const DEMO_EMAIL = "demo@vakyam.app";
const DEMO_PASSWORD = "VakyamDemo2026";

export function LoginPage() {
  const { user, isRestoring, identifyAccount, loginAccount, registerAccount } = useAuth();
  const navigate = useNavigate();

  const [stepMode, setStepMode] = useState<StepMode>("identify");
  const [identifier, setIdentifier] = useState("");
  const [normalizedIdentifier, setNormalizedIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (!isRestoring && user) {
      navigate(user.onboarding_completed ? "/workspace" : "/onboarding", { replace: true });
    }
  }, [user, isRestoring, navigate]);

  const handleIdentifySubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    const trimmed = identifier.trim();
    if (!trimmed) {
      setErrorMsg("Please enter your email address or mobile number.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await identifyAccount(trimmed);
      setNormalizedIdentifier(res.normalized_identifier);
      setPassword("");
      setStepMode(res.registered ? "login" : "register");
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? err.message
          : "Unable to verify your email or phone number right now.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleAuthSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg("");

    if (!password) {
      setErrorMsg("Please enter your password.");
      return;
    }
    if (stepMode === "register" && password.length < 8) {
      setErrorMsg("Please choose a password of at least 8 characters.");
      return;
    }

    setIsSubmitting(true);
    try {
      const account =
        stepMode === "login"
          ? await loginAccount(normalizedIdentifier, password)
          : await registerAccount(normalizedIdentifier, password, displayName);
      navigate(account.onboarding_completed ? "/workspace" : "/onboarding", { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStepMode("login");
      }
      setErrorMsg(
        err instanceof ApiError ? err.message : "Authentication failed. Please try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const signInWithDemo = async () => {
    setErrorMsg("");
    setIsSubmitting(true);
    try {
      const account = await loginAccount(DEMO_EMAIL, DEMO_PASSWORD);
      navigate(account.onboarding_completed ? "/workspace" : "/onboarding", { replace: true });
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? `Demo account not available yet (${err.message}). It is created a few seconds after the server starts.`
          : "Demo account not available yet. Please try again in a few seconds.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const resetToIdentify = () => {
    setStepMode("identify");
    setPassword("");
    setErrorMsg("");
  };

  return (
    <main className="relative overflow-hidden bg-earth-50 py-14 sm:py-20">

      <Container className="relative">
        <div className="mx-auto grid max-w-4xl grid-cols-1 items-center gap-10 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <Badge tone="indigo" className="mb-4">
              <span className="indic-script">స్వాగతం · स्वागत है · Welcome</span>
            </Badge>
            <h1 className="text-3xl font-bold tracking-tight text-earth-900 sm:text-4xl">
              Sign in or get started.
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-earth-500 sm:text-base">
              Enter your mobile number or email. If you are new, you just set a password on the next
              step. No long forms.
            </p>

            <ul className="mt-6 space-y-3 text-sm text-earth-900">
              <li className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-leaf-600" />
                <span>Same screen to sign in or start, in under a minute.</span>
              </li>
              <li className="flex items-start gap-2.5">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                <span>Tell us your language once; Vakyam listens for it every time.</span>
              </li>
              <li className="flex items-start gap-2.5">
                <UserCheck className="mt-0.5 h-4 w-4 shrink-0 text-haldi-500" />
                <span>Your credit book, lists and forms stay safe in your account.</span>
              </li>
            </ul>
          </div>

          <div className="lg:col-span-7">
            <div className="rounded-2xl border border-earth-200 bg-white p-6 sm:p-8">
              <div className="mb-6 flex items-center justify-between border-b border-earth-200 pb-4">
                <VakyamLogo />
                <span className="text-xs font-medium text-earth-500">
                  {stepMode === "identify"
                    ? "Sign in or Get Started"
                    : stepMode === "login"
                      ? "Welcome Back"
                      : "Create Your Account"}
                </span>
              </div>

              {stepMode === "identify" ? (
                <form onSubmit={handleIdentifySubmit} className="space-y-4" noValidate>
                  <div>
                    <label
                      htmlFor="vakyam-identifier"
                      className="block text-sm font-medium text-earth-900"
                    >
                      Email or mobile number <span className="text-brand-600">*</span>
                    </label>
                    <input
                      id="vakyam-identifier"
                      type="text"
                      autoComplete="username"
                      value={identifier}
                      onChange={(e) => setIdentifier(e.target.value)}
                      placeholder="e.g. ravi@example.com or 9876543210"
                      className="mt-1.5 w-full rounded-xl border border-earth-200 bg-earth-50 px-3.5 py-2.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
                    />
                  </div>

                  {errorMsg && (
                    <div
                      role="alert"
                      className="flex items-start gap-2 rounded-xl border border-sindoor-200 bg-sindoor-50 px-3.5 py-2.5 text-xs font-medium text-sindoor-700"
                    >
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{errorMsg}</span>
                    </div>
                  )}

                  <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
                    {isSubmitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Checking...
                      </>
                    ) : (
                      <>
                        Continue
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </Button>
                </form>
              ) : (
                <form onSubmit={handleAuthSubmit} className="space-y-4" noValidate>
                  <div className="flex items-center justify-between gap-2 rounded-xl border border-earth-200 bg-earth-50 px-3.5 py-2.5 text-xs">
                    <span className="truncate font-medium text-earth-900">
                      {normalizedIdentifier}
                    </span>
                    <button
                      type="button"
                      onClick={resetToIdentify}
                      className="inline-flex shrink-0 items-center gap-1 font-medium text-brand-600 hover:underline"
                    >
                      <ArrowLeft className="h-3 w-3" />
                      Change
                    </button>
                  </div>

                  {stepMode === "register" && (
                    <div className="rounded-xl border border-brand-200/80 bg-brand-50/40 px-3.5 py-2.5 text-xs text-brand-900">
                      Welcome to Vakyam! Choose a password below to create your workspace.
                    </div>
                  )}

                  {stepMode === "register" && (
                    <div>
                      <label
                        htmlFor="vakyam-name"
                        className="block text-sm font-medium text-earth-900"
                      >
                        Your name{" "}
                        <span className="text-xs font-normal text-earth-500">(optional)</span>
                      </label>
                      <input
                        id="vakyam-name"
                        type="text"
                        autoComplete="name"
                        value={displayName}
                        onChange={(e) => setDisplayName(e.target.value)}
                        placeholder="How should Vakyam greet you?"
                        className="mt-1.5 w-full rounded-xl border border-earth-200 bg-earth-50 px-3.5 py-2.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
                      />
                    </div>
                  )}

                  <div>
                    <label
                      htmlFor="vakyam-password"
                      className="block text-sm font-medium text-earth-900"
                    >
                      {stepMode === "login" ? "Password" : "Create a password (min 8 characters)"}{" "}
                      <span className="text-brand-600">*</span>
                    </label>
                    <div className="relative mt-1.5">
                      <input
                        id="vakyam-password"
                        type={showPassword ? "text" : "password"}
                        autoComplete={stepMode === "login" ? "current-password" : "new-password"}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder={
                          stepMode === "login" ? "Enter your password" : "At least 8 characters"
                        }
                        className="w-full rounded-xl border border-earth-200 bg-earth-50 py-2.5 pr-10 pl-3.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        className="absolute inset-y-0 right-2.5 flex items-center text-earth-400 hover:text-earth-900"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" />
                        ) : (
                          <Eye className="h-4 w-4" />
                        )}
                      </button>
                    </div>
                  </div>

                  {errorMsg && (
                    <div
                      role="alert"
                      className="flex items-start gap-2 rounded-xl border border-sindoor-200 bg-sindoor-50 px-3.5 py-2.5 text-xs font-medium text-sindoor-700"
                    >
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{errorMsg}</span>
                    </div>
                  )}

                  <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
                    {isSubmitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        {stepMode === "login" ? "Signing in..." : "Creating account..."}
                      </>
                    ) : (
                      <>
                        {stepMode === "login" ? "Sign in to Vakyam" : "Create Account & Continue"}
                        <ArrowRight className="h-4 w-4" />
                      </>
                    )}
                  </Button>
                </form>
              )}
            </div>

            <div className="mt-4 rounded-2xl border border-haldi-200 bg-haldi-50 p-5">
              <div className="flex items-start gap-3">
                <PlayCircle className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-bold text-earth-900">Just exploring? Use the demo account</p>
                  <p className="mt-1 text-xs leading-relaxed text-earth-600">
                    Ready-made workspaces for a kirana credit book, family lists, an Anganwadi survey
                    and a tailor shop. Explore everything and add your own entries.
                  </p>
                  <p className="mt-2 font-mono text-xs text-earth-800">
                    {DEMO_EMAIL} · {DEMO_PASSWORD}
                  </p>
                  <button
                    type="button"
                    onClick={() => void signInWithDemo()}
                    disabled={isSubmitting}
                    className="mt-3 inline-flex h-10 items-center gap-2 rounded-xl bg-brand-600 px-4 text-sm font-bold text-white hover:bg-brand-700 disabled:opacity-60"
                  >
                    {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <PlayCircle className="h-4 w-4" />}
                    Use the demo account
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </Container>
    </main>
  );
}
