import { useRef, useState, type ChangeEvent } from "react";
import { AlertCircle, CheckCircle2, Loader2, Mic, RefreshCw, Square, Upload } from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import { ApiError } from "../../services/authApi";
import {
  apiCancelProcessingRun,
  apiExecuteUseCase,
  apiSubmitClarification,
  apiTranscribeRecording,
  apiUploadWorkspaceRecording,
} from "../../services/workspaceApi";
import type {
  ClarificationAnswerInput,
  ProcessingRunResponse,
  RecordingAttemptItem,
  RecordingUploadResponse,
  UseCaseDescriptorItem,
  WorkspaceListArtifact,
} from "../../types/workspace";
import {
  MAX_RECORDING_DURATION_MS,
  startWavRecorder,
  type ActiveWavRecorder,
  type WavRecordingResult,
} from "../../utils/wavRecorder";
import { ClarificationPromptCard } from "./ClarificationPromptCard";

interface VoiceRecorderPanelProps {
  token: string;
  workspaceId: string;
  useCase: UseCaseDescriptorItem;
  labels: LocalizedLabels;
  /** When set, speech updates this list instead of creating a new one. */
  targetList: WorkspaceListArtifact | null;
  onRunCompleted: (response: ProcessingRunResponse) => void;
  /** Shown as a "Done" button after the voice change is saved. */
  onDone?: () => void;
}

const LANGUAGE_OPTIONS = [
  { value: "", label: "Auto-detect language" },
  { value: "te-IN", label: "Telugu (te-IN)" },
  { value: "hi-IN", label: "Hindi (hi-IN)" },
  { value: "ta-IN", label: "Tamil (ta-IN)" },
  { value: "kn-IN", label: "Kannada (kn-IN)" },
  { value: "ml-IN", label: "Malayalam (ml-IN)" },
  { value: "mr-IN", label: "Marathi (mr-IN)" },
  { value: "bn-IN", label: "Bengali (bn-IN)" },
  { value: "gu-IN", label: "Gujarati (gu-IN)" },
  { value: "en-IN", label: "Indian English (en-IN)" },
];

function createIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `vky-${crypto.randomUUID()}`;
  }
  return `vky-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function VoiceRecorderPanel({
  token,
  workspaceId,
  useCase,
  labels,
  targetList,
  onRunCompleted,
  onDone,
}: VoiceRecorderPanelProps) {
  const recorderRef = useRef<ActiveWavRecorder | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [isRecording, setIsRecording] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);
  // Auto-detect handles mixed-language households; a fixed language is under "More options".
  const [languageOverride, setLanguageOverride] = useState<string>("");
  const [mode, setMode] = useState<"codemix" | "transcribe" | "translate">("codemix");

  const [isUploading, setIsUploading] = useState(false);
  const [isRetryingStt, setIsRetryingStt] = useState(false);
  const [isExecuting, setIsExecuting] = useState(false);
  const [isClarifying, setIsClarifying] = useState(false);

  const [uploadState, setUploadState] = useState<RecordingUploadResponse | null>(null);
  const [latestAttempt, setLatestAttempt] = useState<RecordingAttemptItem | null>(null);
  const [deferredSttError, setDeferredSttError] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState<string | null>(null);
  const [runResponse, setRunResponse] = useState<ProcessingRunResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const activeTranscript =
    latestAttempt?.status === "succeeded" ? latestAttempt.transcript ?? "" : "";

  const resetForNewCapture = () => {
    setUploadState(null);
    setLatestAttempt(null);
    setDeferredSttError(null);
    setIdempotencyKey(null);
    setRunResponse(null);
    setErrorMsg("");
  };

  const runExecuteWithKey = async (
    recId: string,
    attemptId: string | null,
    keyToUse: string,
    retryOfRunId?: string | null,
  ) => {
    setIsExecuting(true);
    setErrorMsg("");
    try {
      const response = await apiExecuteUseCase(token, workspaceId, useCase.id, {
        recording_id: recId,
        transcription_attempt_id: attemptId,
        target_list_id: targetList?.list_id ?? null,
        idempotency_key: keyToUse,
        retry_of_run_id: retryOfRunId ?? null,
      });
      setRunResponse(response);
      onRunCompleted(response);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError ? err.message : "Could not process this voice recording.",
      );
    } finally {
      setIsExecuting(false);
    }
  };

  const handleAudioReady = async (audioBlob: Blob, filename: string) => {
    resetForNewCapture();
    setIsUploading(true);
    try {
      const uploaded = await apiUploadWorkspaceRecording(token, workspaceId, audioBlob, filename, {
        autoTranscribe: true,
        language: languageOverride || null,
        autoDetectLanguage: !languageOverride,
        mode,
      });
      setUploadState(uploaded);
      const recId = uploaded.recording.recording_id;
      const ok = (a: RecordingAttemptItem | null | undefined) =>
        !!a && a.status === "succeeded" && !!a.transcript;
      let attempt = uploaded.latest_transcription;
      const deferred = uploaded.deferred_transcription_error;

      // Speech service dropped the connection without answering: retry once automatically.
      // (Timeouts are not retried; they already took up to a minute.)
      let retryError: string | null = null;
      if (!ok(attempt) && deferred?.code === "PROVIDER_UNAVAILABLE_ERROR") {
        try {
          const again = await apiTranscribeRecording(token, recId, {
            language: languageOverride || null,
            autoDetectLanguage: !languageOverride,
            mode,
          });
          attempt = [...again.attempts].reverse().find(ok) ?? attempt;
        } catch (err) {
          retryError = err instanceof ApiError ? err.message : null;
        }
      }
      setLatestAttempt(attempt);

      if (!attempt || !ok(attempt)) {
        setDeferredSttError(
          retryError ||
            deferred?.message ||
            attempt?.error_message ||
            "Audio saved, but transcription did not succeed yet. Retry transcription below.",
        );
        return;
      }

      const freshKey = createIdempotencyKey();
      setIdempotencyKey(freshKey);
      await runExecuteWithKey(recId, attempt.attempt_id, freshKey);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Audio upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleStartRecording = async () => {
    if (isRecording || isUploading || isExecuting) return;
    resetForNewCapture();
    setElapsedMs(0);
    setAudioLevel(0);

    try {
      const recorder = await startWavRecorder({
        onProgress: (elapsed, level) => {
          setElapsedMs(elapsed);
          if (level > 0) setAudioLevel(level);
        },
        onAutoStop: (result: WavRecordingResult) => {
          recorderRef.current = null;
          setIsRecording(false);
          if (result.blob.size > 44) {
            void handleAudioReady(result.blob, result.filename);
          }
        },
      });
      recorderRef.current = recorder;
      setIsRecording(true);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not access microphone.",
      );
    }
  };

  const handleStopRecording = async () => {
    const active = recorderRef.current;
    if (!active) return;
    recorderRef.current = null;
    setIsRecording(false);
    const result = await active.stop();
    if (result.blob.size <= 44) {
      setErrorMsg("Recording was empty. Please hold and speak clearly.");
      return;
    }
    await handleAudioReady(result.blob, result.filename);
  };

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    await handleAudioReady(file, file.name);
  };

  const handleRetryTranscription = async () => {
    if (!uploadState) return;
    setIsRetryingStt(true);
    setErrorMsg("");
    setDeferredSttError(null);
    try {
      const detail = await apiTranscribeRecording(token, uploadState.recording.recording_id, {
        language: languageOverride || null,
        autoDetectLanguage: !languageOverride,
        mode,
      });
      const succeeded = detail.attempts.find((a) => a.status === "succeeded") ?? detail.attempts[0] ?? null;
      setLatestAttempt(succeeded);
      if (!succeeded || succeeded.status !== "succeeded") {
        setDeferredSttError(
          succeeded?.error_message || "Transcription still did not succeed. Please retry.",
        );
        return;
      }
      const freshKey = idempotencyKey ?? createIdempotencyKey();
      setIdempotencyKey(freshKey);
      await runExecuteWithKey(uploadState.recording.recording_id, succeeded.attempt_id, freshKey);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Retry transcription failed.");
    } finally {
      setIsRetryingStt(false);
    }
  };

  const handleRetryExecuteSameKey = async () => {
    if (!uploadState || !latestAttempt || !idempotencyKey) return;
    await runExecuteWithKey(
      uploadState.recording.recording_id,
      latestAttempt.attempt_id,
      idempotencyKey,
    );
  };

  const handleFreshRetryRun = async () => {
    if (!uploadState || !latestAttempt || !runResponse) return;
    const newKey = createIdempotencyKey();
    setIdempotencyKey(newKey);
    await runExecuteWithKey(
      uploadState.recording.recording_id,
      latestAttempt.attempt_id,
      newKey,
      runResponse.run.run_id,
    );
  };

  const handleClarificationSubmit = async (runId: string, answers: ClarificationAnswerInput[]) => {
    setIsClarifying(true);
    setErrorMsg("");
    try {
      const updated = await apiSubmitClarification(token, runId, answers);
      setRunResponse(updated);
      onRunCompleted(updated);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Clarification submission failed.");
    } finally {
      setIsClarifying(false);
    }
  };

  const handleCancelRun = async (runId: string) => {
    setIsClarifying(true);
    setErrorMsg("");
    try {
      const cancelled = await apiCancelProcessingRun(token, runId);
      setRunResponse(cancelled);
      onRunCompleted(cancelled);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not cancel processing run.");
    } finally {
      setIsClarifying(false);
    }
  };

  const activeRun = runResponse?.run ?? null;

  const isBusy = isUploading || isExecuting || isRetryingStt;
  const { t, en, isNative } = labels;

  return (
    <div>
      {/* Big single action */}
      <div className="flex flex-col items-center py-4 text-center">
        {!isRecording ? (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => void handleStartRecording()}
            aria-label={t.tapToSpeak}
            className="flex h-28 w-28 items-center justify-center rounded-full bg-brand-600 text-white transition-transform hover:bg-brand-700 active:scale-95 disabled:opacity-50"
          >
            {isBusy ? <Loader2 className="h-12 w-12 animate-spin" /> : <Mic className="h-12 w-12" />}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void handleStopRecording()}
            aria-label={t.tapToStop}
            className="relative flex h-28 w-28 items-center justify-center rounded-full bg-sindoor-600 text-white active:scale-95"
          >
            <span
              className="absolute inset-0 rounded-full bg-sindoor-500/40"
              style={{ transform: `scale(${1 + Math.min(audioLevel, 1) * 0.35})` }}
              aria-hidden="true"
            />
            <Square className="relative h-10 w-10 fill-current" />
          </button>
        )}

        <p className="indic-script mt-4 text-lg font-bold text-earth-900">
          {isRecording ? t.tapToStop : isBusy ? t.working : t.tapToSpeak}
        </p>
        {isNative && !isBusy && (
          <p className="text-xs text-earth-400">{isRecording ? en.tapToStop : en.tapToSpeak}</p>
        )}
        {isRecording && (
          <p className="mt-1 text-sm tabular-nums text-earth-500">
            {Math.ceil(elapsedMs / 1000)}s / {Math.floor(MAX_RECORDING_DURATION_MS / 1000)}s
          </p>
        )}
        {!isRecording && !isBusy && !activeRun && targetList && (
          <p className="indic-script mt-2 text-sm text-earth-500">{targetList.title}</p>
        )}
      </div>

      {/* Transcript of what was heard */}
      {(activeTranscript || activeRun?.pinned_transcript) && (
        <p className="indic-script mx-auto mb-3 max-w-md rounded-2xl bg-earth-50 px-4 py-3 text-center text-base text-earth-700">
          &ldquo;{activeRun?.pinned_transcript || activeTranscript}&rdquo;
        </p>
      )}

      {/* Speech recognition failed but audio is saved */}
      {deferredSttError && uploadState && (
        <div className="mb-3 rounded-2xl border border-haldi-200 bg-haldi-50 p-4 text-sm text-haldi-900">
          <p className="indic-script font-semibold">{t.failed}</p>
          <p className="mt-1 text-xs">{deferredSttError}</p>
          <button
            type="button"
            disabled={isRetryingStt}
            onClick={() => void handleRetryTranscription()}
            className="mt-3 inline-flex h-10 items-center gap-1.5 rounded-xl bg-haldi-700 px-4 text-sm font-semibold text-white hover:bg-haldi-800 disabled:opacity-60"
          >
            <RefreshCw className="h-4 w-4" />
            Retry
          </button>
        </div>
      )}

      {errorMsg && (
        <div role="alert" className="mb-3 rounded-2xl border border-sindoor-200 bg-sindoor-50 p-4 text-sm text-sindoor-800">
          <p className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </p>
          {uploadState && latestAttempt?.status === "succeeded" && idempotencyKey && !activeRun && (
            <button
              type="button"
              disabled={isExecuting}
              onClick={() => void handleRetryExecuteSameKey()}
              className="mt-3 inline-flex h-10 items-center gap-1.5 rounded-xl bg-sindoor-700 px-4 text-sm font-semibold text-white hover:bg-sindoor-800"
            >
              <RefreshCw className="h-4 w-4" />
              Retry
            </button>
          )}
        </div>
      )}

      {activeRun && activeRun.status === "awaiting_clarification" && (
        <ClarificationPromptCard
          key={`${activeRun.run_id}-${activeRun.clarification_round}`}
          run={activeRun}
          labels={labels}
          voiceAnswer={{ token, workspaceId }}
          isSubmitting={isClarifying}
          onSubmitAnswers={handleClarificationSubmit}
          onCancelRun={handleCancelRun}
        />
      )}

      {activeRun && activeRun.status === "applied" && (
        <div className="rounded-2xl border border-leaf-200 bg-leaf-50 p-4">
          <p className="indic-script flex items-center gap-2 text-base font-semibold text-leaf-900">
            <CheckCircle2 className="h-5 w-5 text-leaf-600" />
            {t.saved}
            {activeRun.pinned_applied_list_title && ` · ${activeRun.pinned_applied_list_title}`}
          </p>
          {activeRun.summary && (
            <p className="indic-script mt-1 text-sm text-leaf-800">{activeRun.summary}</p>
          )}
          {onDone && (
            <button
              type="button"
              onClick={onDone}
              className="indic-script mt-3 h-11 w-full rounded-xl bg-leaf-600 text-base font-semibold text-white hover:bg-leaf-700"
            >
              {t.done}
            </button>
          )}
        </div>
      )}

      {activeRun && activeRun.status === "no_op" && (
        <div className="rounded-2xl border border-earth-200 bg-earth-50 p-4 text-sm text-earth-600">
          <p className="indic-script font-semibold text-earth-900">{t.noChange}</p>
          {activeRun.summary && <p className="mt-1">{activeRun.summary}</p>}
        </div>
      )}

      {activeRun && activeRun.status === "not_implemented" && (
        <div className="rounded-2xl border border-haldi-200 bg-haldi-50 p-4 text-sm text-haldi-900">
          <p className="font-semibold">Voice saved, but automatic list making is turned off.</p>
          <p className="mt-1 text-xs">{activeRun.error_message}</p>
        </div>
      )}

      {activeRun &&
        (activeRun.status === "failed" ||
          activeRun.status === "stale" ||
          activeRun.status === "expired" ||
          activeRun.status === "cancelled") && (
          <div className="rounded-2xl border border-sindoor-200 bg-sindoor-50 p-4 text-sm text-sindoor-800">
            <p className="indic-script font-semibold">{t.failed}</p>
            {(activeRun.error_message || activeRun.summary) && (
              <p className="mt-1 text-xs">{activeRun.error_message || activeRun.summary}</p>
            )}
            {activeRun.status !== "cancelled" && uploadState && latestAttempt && (
              <button
                type="button"
                disabled={isExecuting}
                onClick={() => void handleFreshRetryRun()}
                className="mt-3 inline-flex h-10 items-center gap-1.5 rounded-xl bg-sindoor-700 px-4 text-sm font-semibold text-white hover:bg-sindoor-800"
              >
                <RefreshCw className="h-4 w-4" />
                Retry
              </button>
            )}
          </div>
        )}

      {/* Rarely needed settings stay out of the way */}
      <details className="mt-5 rounded-2xl border border-earth-200 px-4 py-3 text-sm text-earth-600">
        <summary className="cursor-pointer select-none font-medium text-earth-500">
          More options
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="block text-xs font-semibold text-earth-900">Language</span>
            <select
              value={languageOverride}
              disabled={isRecording || isBusy}
              onChange={(e) => setLanguageOverride(e.target.value)}
              className="mt-1 h-10 w-full rounded-lg border border-earth-200 bg-white px-3 text-sm"
            >
              {LANGUAGE_OPTIONS.map((opt) => (
                <option key={opt.value || "auto"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="block text-xs font-semibold text-earth-900">Writing style</span>
            <select
              value={mode}
              disabled={isRecording || isBusy}
              onChange={(e) => setMode(e.target.value as "codemix" | "transcribe" | "translate")}
              className="mt-1 h-10 w-full rounded-lg border border-earth-200 bg-white px-3 text-sm"
            >
              <option value="codemix">My language + English words</option>
              <option value="transcribe">Only my language's script</option>
              <option value="translate">Translate to English</option>
            </select>
          </label>
        </div>
        <input
          ref={fileInputRef}
          type="file"
          accept=".wav,.mp3,.m4a,.flac,audio/wav,audio/mpeg,audio/mp4,audio/flac"
          onChange={(e) => void handleFileChange(e)}
          className="hidden"
        />
        <button
          type="button"
          disabled={isRecording || isBusy}
          onClick={() => fileInputRef.current?.click()}
          className="mt-3 inline-flex h-10 items-center gap-1.5 rounded-lg border border-earth-200 bg-white px-3 text-sm font-medium text-earth-900 hover:border-brand-300 disabled:opacity-50"
        >
          <Upload className="h-4 w-4 text-brand-600" />
          Upload a recording
        </button>
      </details>
    </div>
  );
}
