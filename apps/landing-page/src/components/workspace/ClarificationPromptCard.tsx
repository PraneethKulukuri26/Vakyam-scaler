import { useRef, useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Mic, Send, Square } from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import { apiDeleteRecording, apiUploadWorkspaceRecording } from "../../services/workspaceApi";
import type { ClarificationAnswerInput, ProcessingRunArtifact } from "../../types/workspace";
import { startWavRecorder, type ActiveWavRecorder } from "../../utils/wavRecorder";

interface ClarificationPromptCardProps {
  run: ProcessingRunArtifact;
  labels: LocalizedLabels;
  isSubmitting: boolean;
  onSubmitAnswers: (runId: string, answers: ClarificationAnswerInput[]) => Promise<void>;
  onCancelRun: (runId: string) => Promise<void>;
  /** Enables answering by voice: the reply is recorded, transcribed, then shown for review. */
  voiceAnswer?: { token: string; workspaceId: string };
}

interface AnswerDraft {
  selectedOptionId: string | null;
  customText: string;
}

const SPOKEN_ANSWER_MAX_MS = 15_000;

export function ClarificationPromptCard({
  run,
  labels,
  isSubmitting,
  onSubmitAnswers,
  onCancelRun,
  voiceAnswer,
}: ClarificationPromptCardProps) {
  const { t } = labels;
  const questions = run.pending_clarifications;
  const [drafts, setDrafts] = useState<Record<string, AnswerDraft>>({});
  const [localError, setLocalError] = useState("");
  const [listeningFor, setListeningFor] = useState<string | null>(null);
  const [transcribingFor, setTranscribingFor] = useState<string | null>(null);
  const recorderRef = useRef<ActiveWavRecorder | null>(null);

  const draftFor = (questionId: string): AnswerDraft =>
    drafts[questionId] ?? { selectedOptionId: null, customText: "" };

  const setDraft = (questionId: string, draft: AnswerDraft) => {
    setLocalError("");
    setDrafts((prev) => ({ ...prev, [questionId]: draft }));
  };

  const submit = async (overrides: Record<string, AnswerDraft> = {}) => {
    const answers: ClarificationAnswerInput[] = [];
    for (const q of questions) {
      const draft = overrides[q.question_id] ?? draftFor(q.question_id);
      const text = draft.customText.trim();
      if (!draft.selectedOptionId && !text) {
        setLocalError(t.answerRequired);
        return;
      }
      answers.push({
        question_id: q.question_id,
        selected_option_id: draft.selectedOptionId,
        answer_text: text || null,
      });
    }
    await onSubmitAnswers(run.run_id, answers);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await submit();
  };

  const handleOption = async (questionId: string, optionId: string) => {
    const draft = { selectedOptionId: optionId, customText: "" };
    setDraft(questionId, draft);
    // With a single question, one tap is the whole answer.
    if (questions.length === 1) await submit({ [questionId]: draft });
  };

  const transcribeAnswer = async (questionId: string, blob: Blob, filename: string) => {
    if (!voiceAnswer) return;
    setTranscribingFor(questionId);
    try {
      const uploaded = await apiUploadWorkspaceRecording(
        voiceAnswer.token,
        voiceAnswer.workspaceId,
        blob,
        filename,
        { autoTranscribe: true, autoDetectLanguage: true, mode: "codemix" },
      );
      const text = uploaded.latest_transcription?.transcript?.trim() ?? "";
      // The reply audio is only a means to get text; do not keep it.
      void apiDeleteRecording(voiceAnswer.token, uploaded.recording.recording_id).catch(() => {});
      if (!text) {
        setLocalError(t.failed);
        return;
      }
      setDraft(questionId, { selectedOptionId: null, customText: text });
    } catch {
      setLocalError(t.failed);
    } finally {
      setTranscribingFor(null);
    }
  };

  const toggleListening = async (questionId: string) => {
    const active = recorderRef.current;
    if (active) {
      recorderRef.current = null;
      setListeningFor(null);
      const result = await active.stop();
      if (result.blob.size > 44) await transcribeAnswer(questionId, result.blob, result.filename);
      return;
    }
    try {
      setLocalError("");
      recorderRef.current = await startWavRecorder({
        maxDurationMs: SPOKEN_ANSWER_MAX_MS,
        onAutoStop: (result) => {
          recorderRef.current = null;
          setListeningFor(null);
          if (result.blob.size > 44) void transcribeAnswer(questionId, result.blob, result.filename);
        },
      });
      setListeningFor(questionId);
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : t.failed);
    }
  };

  const busy = isSubmitting || transcribingFor !== null;

  return (
    <form onSubmit={handleSubmit} className="mt-3 space-y-4">
      {questions.map((question) => {
        const current = draftFor(question.question_id);
        const isListening = listeningFor === question.question_id;
        const isTranscribing = transcribingFor === question.question_id;
        return (
          <div key={question.question_id} className="rounded-2xl bg-white p-4">
            <p className="indic-script text-lg font-bold leading-snug text-earth-900">
              {question.prompt}
            </p>

            {question.options.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {question.options.map((opt) => {
                  const active = current.selectedOptionId === opt.option_id;
                  return (
                    <button
                      key={opt.option_id}
                      type="button"
                      disabled={busy}
                      onClick={() => void handleOption(question.question_id, opt.option_id)}
                      className={`indic-script min-h-12 rounded-2xl border px-4 py-2 text-base font-semibold transition-colors disabled:opacity-60 ${
 active
                          ? "border-brand-600 bg-brand-600 text-white"
                          : "border-brand-200 bg-brand-50 text-brand-800 hover:border-brand-600"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            )}

            {question.allow_custom_answer && (
              <div className="mt-3 flex items-center gap-2">
                <input
                  type="text"
                  disabled={busy || isListening}
                  value={current.customText}
                  onChange={(e) =>
                    setDraft(question.question_id, {
                      selectedOptionId: null,
                      customText: e.target.value,
                    })
                  }
                  placeholder={isListening ? t.listening : t.answerPlaceholder}
                  maxLength={500}
                  className="indic-script h-12 min-w-0 flex-1 rounded-2xl border border-earth-200 bg-earth-50 px-4 text-base text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none"
                />
                {voiceAnswer && (
                  <button
                    type="button"
                    disabled={isSubmitting || isTranscribing}
                    onClick={() => void toggleListening(question.question_id)}
                    aria-label={isListening ? t.tapToStop : t.speak}
                    className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-white disabled:opacity-60 ${
 isListening ? "bg-sindoor-600" : "bg-brand-600 hover:bg-brand-700"
                    }`}
                  >
                    {isTranscribing ? (
                      <Loader2 className="h-5 w-5 animate-spin" />
                    ) : isListening ? (
                      <Square className="h-4 w-4 fill-current" />
                    ) : (
                      <Mic className="h-5 w-5" />
                    )}
                  </button>
                )}
              </div>
            )}
          </div>
        );
      })}

      {localError && (
        <p
          role="alert"
          className="indic-script flex items-start gap-2 rounded-xl bg-sindoor-50 px-3 py-2 text-sm text-sindoor-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{localError}</span>
        </p>
      )}

      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          disabled={isSubmitting}
          onClick={() => void onCancelRun(run.run_id)}
          className="indic-script h-11 rounded-xl px-3 text-sm font-medium text-earth-500 hover:bg-white hover:text-sindoor-700 disabled:opacity-50"
        >
          {t.skip}
        </button>
        <button
          type="submit"
          disabled={busy}
          className="indic-script inline-flex h-12 items-center gap-2 rounded-2xl bg-brand-600 px-6 text-base font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {isSubmitting ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
          {t.send}
        </button>
      </div>
    </form>
  );
}
