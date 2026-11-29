import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  HelpCircle,
  Loader2,
  Mic,
  Plus,
  Send,
  Square,
  Trash2,
  Undo2,
} from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import { ApiError } from "../../services/authApi";
import {
  apiEditForm,
  apiExportForm,
  apiFillForm,
  apiGetForm,
  apiSkipFormQuestion,
  apiSubmitForm,
  apiUndoForm,
} from "../../services/formsApi";
import { apiDeleteRecording, apiUploadWorkspaceRecording } from "../../services/workspaceApi";
import type {
  FormContainer,
  FormEditOp,
  FormFieldDef,
  FormGroupDef,
  FormNode,
  FormQuestion,
  FormRepeatNode,
  FormValueEntry,
  FormView,
} from "../../types/forms";
import { displayValue, isVisible, itemSummary, lbl, newIdempotencyKey, yesNo } from "../../utils/formView";
import { startWavRecorder, type ActiveWavRecorder } from "../../utils/wavRecorder";
import { Sheet } from "./Sheet";

interface FormSheetProps {
  submissionId: string | null;
  token: string;
  workspaceId: string;
  labels: LocalizedLabels;
  language: string | null;
  onClose: () => void;
  onChanged: (view: FormView) => void;
}

type Busy = null | "voice" | "edit" | "submit" | "undo" | "export";

/** Full form screen: speak to fill, answer only the gaps, review, submit. */
export function FormSheet({ submissionId, token, workspaceId, labels, language, onClose, onChanged }: FormSheetProps) {
  const { t } = labels;
  const [view, setView] = useState<FormView | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState("");
  const [needsWarningConfirm, setNeedsWarningConfirm] = useState(false);

  useEffect(() => {
    if (!submissionId) {
      setView(null);
      return;
    }
    let active = true;
    setError("");
    apiGetForm(token, submissionId)
      .then((v) => active && setView(v))
      .catch((err) => active && setError(err instanceof ApiError ? err.message : t.failed));
    return () => {
      active = false;
    };
  }, [submissionId, token, t.failed]);

  const apply = useCallback(
    (next: FormView) => {
      setView(next);
      onChanged(next);
    },
    [onChanged],
  );

  const run = useCallback(
    async (kind: Busy, action: () => Promise<FormView>) => {
      setBusy(kind);
      setError("");
      try {
        apply(await action());
      } catch (err) {
        if (err instanceof ApiError && err.code === "FORM_REVISION_CONFLICT" && submissionId) {
          apply(await apiGetForm(token, submissionId));
        }
        if (err instanceof ApiError && err.code === "FORM_HAS_WARNINGS") {
          setNeedsWarningConfirm(true);
        } else {
          setError(err instanceof ApiError ? err.message : t.failed);
        }
      } finally {
        setBusy(null);
      }
    },
    [apply, submissionId, token, t.failed],
  );

  if (!submissionId) return null;
  const draft = view?.submission.status === "draft";
  const rev = view?.submission.revision ?? 1;

  const edit = (ops: FormEditOp[]) =>
    view && run("edit", () => apiEditForm(token, view.submission.submission_id, rev, ops));

  const fillVoice = (recordingId: string, attemptId: string | null, answeringIssueId?: string) =>
    view &&
    run("voice", () =>
      apiFillForm(token, view.submission.submission_id, {
        idempotency_key: newIdempotencyKey(),
        recording_id: recordingId,
        transcription_attempt_id: attemptId,
        answering_issue_id: answeringIssueId ?? null,
      }),
    );

  const fillText = (text: string, answeringIssueId?: string) =>
    view &&
    run("voice", () =>
      apiFillForm(token, view.submission.submission_id, {
        idempotency_key: newIdempotencyKey(),
        text,
        answering_issue_id: answeringIssueId ?? null,
      }),
    );

  const exportCsv = async () => {
    if (!view) return;
    setBusy("export");
    try {
      const blob = await apiExportForm(token, view.submission.submission_id, "csv");
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${view.submission.title.replace(/[\\/:*?"<>|]+/g, " ").trim() || "form"}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.failed);
    } finally {
      setBusy(null);
    }
  };

  const errors = view?.issues.filter((i) => i.level === "error") ?? [];

  return (
    <Sheet open title={view?.submission.title ?? t.form} subtitle={view?.template.title} onClose={onClose}>
      {!view ? (
        <div className="flex justify-center py-16">
          {error ? <p className="text-sm text-sindoor-700">{error}</p> : <Loader2 className="h-6 w-6 animate-spin text-brand-600" />}
        </div>
      ) : (
        <div className="space-y-4">
          {/* Progress */}
          <div>
            <div className="flex items-baseline justify-between">
              <p className="indic-script text-base font-semibold text-earth-900">
                {view.completion.answered} / {view.completion.required} {t.filledOf}
              </p>
              {!draft && (
                <span className="indic-script inline-flex items-center gap-1 rounded-full bg-leaf-50 px-3 py-1 text-sm font-semibold text-leaf-700">
                  <CheckCircle2 className="h-4 w-4" /> {t.submitted}
                </span>
              )}
            </div>
            <div className="mt-2 h-3 overflow-hidden rounded-full bg-earth-100">
              <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${view.completion.percent}%` }} />
            </div>
          </div>

          {/* Speak */}
          {draft && (
            <RecordButton
              token={token}
              workspaceId={workspaceId}
              labels={labels}
              big
              busy={busy === "voice"}
              disabled={busy !== null}
              onRecorded={(rec, attempt) => fillVoice(rec, attempt)}
              onError={setError}
            />
          )}

          {view.last_run && (
            <LastRunNote run={view.last_run} labels={labels} />
          )}
          {error && (
            <p role="alert" className="indic-script flex items-start gap-2 rounded-xl bg-sindoor-50 px-3 py-2 text-sm text-sindoor-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> {error}
            </p>
          )}

          {/* Questions: only the gaps */}
          {draft && (view.questions.length > 0 || view.ai_questions.length > 0) && (
            <section className="rounded-2xl border border-haldi-200 bg-haldi-50/60 p-4">
              <p className="indic-script mb-3 flex items-center gap-2 text-base font-semibold text-haldi-900">
                <HelpCircle className="h-5 w-5" /> {t.questionsTitle}
              </p>
              <div className="space-y-3">
                {view.ai_questions.map((q, i) => (
                  <QuestionCard
                    key={`ai-${i}`}
                    prompt={q.prompt}
                    options={q.options.map((o) => ({ value: o, label: o }))}
                    labels={labels}
                    token={token}
                    workspaceId={workspaceId}
                    disabled={busy !== null}
                    onOption={(o) => fillText(o.label)}
                    onText={(text) => fillText(text)}
                    onVoice={(rec, attempt) => fillVoice(rec, attempt)}
                    onError={setError}
                  />
                ))}
                {view.questions.map((q) => (
                  <QuestionCard
                    key={q.issue_id}
                    prompt={q.prompt}
                    options={q.options}
                    labels={labels}
                    token={token}
                    workspaceId={workspaceId}
                    disabled={busy !== null}
                    onOption={(o) => q.path && edit([{ op_type: "set_value", path: q.path, value: o.value }])}
                    onDontKnow={q.path ? () => edit([{ op_type: "mark_state", path: q.path!, state: "unknown" }]) : undefined}
                    onSkip={() => run("edit", () => apiSkipFormQuestion(token, view.submission.submission_id, q.issue_id))}
                    onText={(text) => fillText(text, q.issue_id)}
                    onVoice={(rec, attempt) => fillVoice(rec, attempt, q.issue_id)}
                    onError={setError}
                    question={q}
                  />
                ))}
              </div>
            </section>
          )}

          {/* Sections */}
          {view.template.sections.map((section) => (
            <SectionCard
              key={section.key}
              group={section}
              node={view.data[section.key]}
              pathPrefix=""
              labels={labels}
              language={language}
              editable={draft && busy === null}
              onEdit={edit}
            />
          ))}

          {/* Actions */}
          {draft ? (
            <div className="space-y-2">
              {needsWarningConfirm && (
                <div className="flex items-center justify-between gap-2 rounded-xl bg-haldi-50 px-3 py-2">
                  <span className="indic-script text-sm font-medium text-haldi-900">{t.warnings}</span>
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => {
                      setNeedsWarningConfirm(false);
                      void run("submit", () => apiSubmitForm(token, view.submission.submission_id, rev, true));
                    }}
                    className="indic-script h-10 rounded-xl bg-haldi-600 px-4 text-sm font-semibold text-white"
                  >
                    {t.submitAnyway}
                  </button>
                </div>
              )}
              {errors.length > 0 && (
                <p className="indic-script text-sm text-earth-500">
                  {t.mustFix}: {errors.length}
                </p>
              )}
              <div className="flex gap-2">
                <ActionButton
                  icon={<Undo2 className="h-5 w-5" />}
                  label={t.undo}
                  disabled={busy !== null || rev <= 1}
                  onClick={() => run("undo", () => apiUndoForm(token, view.submission.submission_id, rev))}
                />
                <ActionButton
                  icon={busy === "export" ? <Loader2 className="h-5 w-5 animate-spin" /> : <Download className="h-5 w-5" />}
                  label={t.exportCsv}
                  disabled={busy !== null}
                  onClick={() => void exportCsv()}
                />
                <button
                  type="button"
                  disabled={busy !== null || errors.length > 0}
                  onClick={() => run("submit", () => apiSubmitForm(token, view.submission.submission_id, rev, false))}
                  className="indic-script flex h-14 flex-1 items-center justify-center gap-2 rounded-2xl bg-leaf-600 text-base font-semibold text-white hover:bg-leaf-700 disabled:opacity-50"
                >
                  {busy === "submit" ? <Loader2 className="h-5 w-5 animate-spin" /> : <CheckCircle2 className="h-5 w-5" />}
                  {t.submitForm}
                </button>
              </div>
            </div>
          ) : (
            <ActionButton
              icon={<Download className="h-5 w-5" />}
              label={t.exportCsv}
              disabled={busy !== null}
              onClick={() => void exportCsv()}
            />
          )}
        </div>
      )}
    </Sheet>
  );
}

// ------------------------------------------------------------------ pieces

function LastRunNote({ run, labels }: { run: NonNullable<FormView["last_run"]>; labels: LocalizedLabels }) {
  const { t } = labels;
  const ok = run.status === "applied" || run.status === "clarify";
  return (
    <div className={`rounded-2xl px-4 py-3 text-sm ${ok ? "bg-leaf-50 text-leaf-900" : "bg-earth-50 text-earth-600"}`}>
      {run.transcript && (
        <p className="indic-script line-clamp-2 text-xs text-earth-500">
          <Mic className="mr-1 inline h-3.5 w-3.5" />
          &ldquo;{run.transcript}&rdquo;
        </p>
      )}
      <p className="indic-script mt-1 font-medium">
        {run.status === "failed" ? t.failed : run.status === "no_op" ? t.noChange : run.summary || t.saved}
      </p>
    </div>
  );
}

function ActionButton({ icon, label, disabled, onClick }: { icon: ReactNode; label: string; disabled?: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="flex h-14 min-w-[4.5rem] flex-col items-center justify-center gap-0.5 rounded-2xl border border-earth-200 bg-white px-3 text-earth-700 hover:border-brand-300 disabled:opacity-50"
    >
      {icon}
      <span className="indic-script text-[11px] font-semibold">{label}</span>
    </button>
  );
}

/** Records audio, uploads it (with transcription), and hands back the recording ids. */
function RecordButton({
  token,
  workspaceId,
  labels,
  big = false,
  busy,
  disabled,
  onRecorded,
  onError,
}: {
  token: string;
  workspaceId: string;
  labels: LocalizedLabels;
  big?: boolean;
  busy: boolean;
  disabled: boolean;
  onRecorded: (recordingId: string, attemptId: string | null) => void;
  onError: (message: string) => void;
}) {
  const { t, en, isNative } = labels;
  const recorderRef = useRef<ActiveWavRecorder | null>(null);
  const [recording, setRecording] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  const upload = async (blob: Blob, filename: string) => {
    setUploading(true);
    try {
      const res = await apiUploadWorkspaceRecording(token, workspaceId, blob, filename, {
        autoTranscribe: true,
        autoDetectLanguage: true,
        mode: "codemix",
      });
      const attempt = res.latest_transcription;
      if (!attempt || attempt.status !== "succeeded" || !attempt.transcript) {
        void apiDeleteRecording(token, res.recording.recording_id).catch(() => {});
        onError(t.failed);
        return;
      }
      onRecorded(res.recording.recording_id, attempt.attempt_id);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : t.failed);
    } finally {
      setUploading(false);
    }
  };

  const toggle = async () => {
    const active = recorderRef.current;
    if (active) {
      recorderRef.current = null;
      setRecording(false);
      const result = await active.stop();
      if (result.blob.size > 44) await upload(result.blob, result.filename);
      return;
    }
    try {
      recorderRef.current = await startWavRecorder({
        onProgress: (ms) => setElapsed(ms),
        onAutoStop: (result) => {
          recorderRef.current = null;
          setRecording(false);
          if (result.blob.size > 44) void upload(result.blob, result.filename);
        },
      });
      setElapsed(0);
      setRecording(true);
    } catch (err) {
      onError(err instanceof Error ? err.message : t.failed);
    }
  };

  const working = busy || uploading;
  if (!big) {
    return (
      <button
        type="button"
        disabled={(disabled && !recording) || uploading}
        onClick={() => void toggle()}
        aria-label={recording ? t.tapToStop : t.speak}
        className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-white disabled:opacity-50 ${recording ? "bg-sindoor-600" : "bg-brand-600"}`}
      >
        {working ? <Loader2 className="h-5 w-5 animate-spin" /> : recording ? <Square className="h-4 w-4 fill-current" /> : <Mic className="h-5 w-5" />}
      </button>
    );
  }
  return (
    <button
      type="button"
      disabled={(disabled && !recording) || uploading}
      onClick={() => void toggle()}
      className={`flex h-16 w-full items-center justify-center gap-3 rounded-full text-white transition-transform active:scale-[0.98] disabled:opacity-60 ${recording ? "bg-sindoor-600 " : "bg-brand-600 "}`}
    >
      {working ? <Loader2 className="h-6 w-6 animate-spin" /> : recording ? <Square className="h-5 w-5 fill-current" /> : <Mic className="h-7 w-7" />}
      <span className="flex flex-col items-start leading-tight">
        <span className="indic-script text-lg font-bold">
          {working ? t.working : recording ? `${t.tapToStop} · ${Math.ceil(elapsed / 1000)}s` : t.formSpeak}
        </span>
        {isNative && !working && <span className="text-[11px] text-brand-100">{recording ? en.tapToStop : en.formSpeak}</span>}
      </span>
    </button>
  );
}

function QuestionCard({
  prompt,
  options,
  labels,
  token,
  workspaceId,
  disabled,
  onOption,
  onDontKnow,
  onSkip,
  onText,
  onVoice,
  onError,
  question,
}: {
  prompt: string;
  options: { value: string; label: string }[];
  labels: LocalizedLabels;
  token: string;
  workspaceId: string;
  disabled: boolean;
  onOption: (option: { value: string; label: string }) => void;
  onDontKnow?: () => void;
  onSkip?: () => void;
  onText: (text: string) => void;
  onVoice: (recordingId: string, attemptId: string | null) => void;
  onError: (message: string) => void;
  question?: FormQuestion;
}) {
  const { t } = labels;
  const [text, setText] = useState("");
  const canType = !question || question.kind !== "conflict";
  return (
    <div className="rounded-2xl bg-white p-3">
      <p className="indic-script text-base font-bold leading-snug text-earth-900">{prompt}</p>
      {options.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2">
          {options.map((o) => (
            <button
              key={`${o.value}-${o.label}`}
              type="button"
              disabled={disabled}
              onClick={() => onOption(o)}
              className="indic-script min-h-11 rounded-2xl border border-brand-200 bg-brand-50 px-4 text-base font-semibold text-brand-800 hover:border-brand-600 disabled:opacity-50"
            >
              {o.label}
            </button>
          ))}
        </div>
      )}
      {canType && (
        <form
          className="mt-2 flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) {
              onText(text.trim());
              setText("");
            }
          }}
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={disabled}
            placeholder={t.answerPlaceholder}
            className="indic-script h-12 min-w-0 flex-1 rounded-2xl border border-earth-200 bg-earth-50 px-4 text-base focus:border-brand-600 focus:bg-white focus:outline-none"
          />
          {text.trim() ? (
            <button type="submit" disabled={disabled} aria-label={t.send} className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-600 text-white disabled:opacity-50">
              <Send className="h-5 w-5" />
            </button>
          ) : (
            <RecordButton token={token} workspaceId={workspaceId} labels={labels} busy={false} disabled={disabled} onRecorded={onVoice} onError={onError} />
          )}
        </form>
      )}
      {(onDontKnow || onSkip) && (
        <div className="mt-2 flex gap-2">
          {onDontKnow && (
            <button type="button" disabled={disabled} onClick={onDontKnow} className="indic-script h-10 rounded-xl border border-earth-200 px-3 text-sm font-medium text-earth-600 hover:bg-earth-50 disabled:opacity-50">
              {t.dontKnow}
            </button>
          )}
          {onSkip && (
            <button type="button" disabled={disabled} onClick={onSkip} className="indic-script h-10 rounded-xl px-3 text-sm font-medium text-earth-500 hover:bg-earth-50 disabled:opacity-50">
              {t.skip}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function isRepeat(node: FormNode | undefined): node is FormRepeatNode {
  return !!node && Array.isArray((node as FormRepeatNode).items);
}

function SectionCard({
  group,
  node,
  pathPrefix,
  labels,
  language,
  editable,
  onEdit,
}: {
  group: FormGroupDef;
  node: FormNode | undefined;
  pathPrefix: string;
  labels: LocalizedLabels;
  language: string | null;
  editable: boolean;
  onEdit: (ops: FormEditOp[]) => void;
}) {
  const { t } = labels;
  const groupPath = `${pathPrefix}${group.key}`;
  const [confirmRemove, setConfirmRemove] = useState<string | null>(null);

  if (group.repeat) {
    const items = isRepeat(node) ? node.items : [];
    return (
      <section>
        <h3 className="indic-script mb-2 text-sm font-semibold uppercase tracking-wide text-brand-600">{lbl(group.labels, language)}</h3>
        <div className="space-y-3">
          {items.map((item, index) => {
            const itemPath = `${groupPath}[@${item.id}]`;
            return (
              <div key={item.id} className="rounded-2xl border border-earth-200 bg-white">
                <div className="flex items-center justify-between gap-2 border-b border-earth-100 px-4 py-2.5">
                  <p className="indic-script text-base font-bold text-earth-900">{itemSummary(group, item, index, language)}</p>
                  {editable &&
                    (confirmRemove === item.id ? (
                      <span className="flex gap-1.5">
                        <button type="button" onClick={() => setConfirmRemove(null)} className="indic-script h-9 rounded-lg border border-earth-200 px-3 text-sm">{t.cancel}</button>
                        <button type="button" onClick={() => onEdit([{ op_type: "remove_item", item_path: itemPath }])} className="indic-script h-9 rounded-lg bg-sindoor-600 px-3 text-sm font-semibold text-white">{t.removeItem}</button>
                      </span>
                    ) : (
                      <button type="button" aria-label={t.removeItem} onClick={() => setConfirmRemove(item.id ?? null)} className="flex h-9 w-9 items-center justify-center rounded-full text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    ))}
                </div>
                <FieldList group={group} container={item} pathPrefix={`${itemPath}.`} labels={labels} language={language} editable={editable} onEdit={onEdit} />
              </div>
            );
          })}
          {editable && items.length < group.max_items && (
            <button
              type="button"
              onClick={() => onEdit([{ op_type: "add_item", group_path: groupPath, client_ref: "new" }])}
              className="indic-script flex h-12 w-full items-center justify-center gap-2 rounded-2xl border border-dashed border-earth-300 text-base font-medium text-earth-600 hover:border-brand-600 hover:text-brand-600"
            >
              <Plus className="h-5 w-5" /> {t.addItem} · {lbl(group.item_labels, language)}
            </button>
          )}
        </div>
      </section>
    );
  }

  const container = node as FormContainer | undefined;
  return (
    <section>
      <h3 className="indic-script mb-2 text-sm font-semibold uppercase tracking-wide text-brand-600">{lbl(group.labels, language)}</h3>
      <div className="rounded-2xl border border-earth-200 bg-white">
        <FieldList group={group} container={container} pathPrefix={`${groupPath}.`} labels={labels} language={language} editable={editable} onEdit={onEdit} />
      </div>
    </section>
  );
}

function FieldList({
  group,
  container,
  pathPrefix,
  labels,
  language,
  editable,
  onEdit,
}: {
  group: FormGroupDef;
  container: FormContainer | undefined;
  pathPrefix: string;
  labels: LocalizedLabels;
  language: string | null;
  editable: boolean;
  onEdit: (ops: FormEditOp[]) => void;
}) {
  return (
    <ul className="divide-y divide-earth-100">
      {group.fields
        .filter((field) => isVisible(field.visible_if, container))
        .map((field) => (
          <FieldRow
            key={field.key}
            field={field}
            entry={container?.values?.[field.key]}
            path={`${pathPrefix}${field.key}`}
            labels={labels}
            language={language}
            editable={editable}
            onEdit={onEdit}
          />
        ))}
    </ul>
  );
}

const STATE_STYLE: Record<string, string> = {
  filled: "bg-leaf-500",
  inferred: "bg-neel-500",
  approximate: "bg-haldi-400",
  unknown: "bg-earth-400",
  declined: "bg-earth-400",
  conflict: "bg-sindoor-500",
};

function FieldRow({
  field,
  entry,
  path,
  labels,
  language,
  editable,
  onEdit,
}: {
  field: FormFieldDef;
  entry: FormValueEntry | undefined;
  path: string;
  labels: LocalizedLabels;
  language: string | null;
  editable: boolean;
  onEdit: (ops: FormEditOp[]) => void;
}) {
  const { t } = labels;
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const state = entry?.state ?? "missing";
  const shown =
    state === "unknown" ? t.tagUnknown : state === "declined" ? t.tagDeclined : displayValue(field, entry?.value, language);
  const tag =
    state === "inferred" ? t.tagInferred : state === "approximate" ? t.tagApprox : state === "conflict" ? t.tagConflict : null;
  const dot = STATE_STYLE[state] ?? (field.required ? "bg-haldi-400" : "bg-earth-200");
  const setValue = (value: string) => {
    onEdit([{ op_type: "set_value", path, value }]);
    setOpen(false);
  };
  const [yes, no] = yesNo(language);

  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-earth-50/60"
      >
        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${dot}`} aria-hidden="true" />
        <span className="indic-script min-w-0 flex-1 text-sm text-earth-500">
          {lbl(field.labels, language)}
          {field.required && state === "missing" && <span className="ml-1 text-haldi-600">*</span>}
        </span>
        <span className="indic-script max-w-[55%] truncate text-right text-base font-semibold text-earth-900">
          {shown || <span className="font-normal text-earth-300">—</span>}
        </span>
        {tag && (
          <span className={`indic-script shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${state === "conflict" ? "bg-sindoor-50 text-sindoor-700" : "bg-neel-50 text-neel-700"}`}>
            {tag}
          </span>
        )}
      </button>
      {open && (
        <div className="space-y-2 bg-earth-50/60 px-4 pb-3 pt-1">
          {entry?.quote && (
            <p className="indic-script text-sm text-earth-600">
              <Mic className="mr-1 inline h-3.5 w-3.5 text-earth-400" />
              {t.youSaid}: &ldquo;{entry.quote}&rdquo;
            </p>
          )}
          {state === "conflict" && entry?.alternate && (
            <p className="indic-script text-sm text-sindoor-700">
              {displayValue(field, entry.value, language)} / {displayValue(field, entry.alternate.value, language)}
            </p>
          )}
          {editable && (
            <div className="flex flex-wrap items-center gap-2">
              {field.type === "boolean" ? (
                [["true", yes], ["false", no]].map(([v, label]) => (
                  <Chip key={v} label={label} onClick={() => setValue(v)} />
                ))
              ) : field.options.length > 0 ? (
                field.options.map((o) => <Chip key={o.code} label={lbl(o.labels, language)} onClick={() => setValue(o.code)} />)
              ) : (
                <form
                  className="flex w-full gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (draft.trim()) setValue(draft.trim());
                  }}
                >
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    type={field.type === "date" ? "date" : "text"}
                    inputMode={["integer", "decimal", "measurement", "phone"].includes(field.type) ? "decimal" : undefined}
                    placeholder={shown || lbl(field.labels, language)}
                    className="indic-script h-11 min-w-0 flex-1 rounded-xl border border-earth-200 bg-white px-3 text-base focus:border-brand-600 focus:outline-none"
                  />
                  <button type="submit" className="indic-script h-11 rounded-xl bg-brand-600 px-4 text-sm font-semibold text-white">
                    {t.save}
                  </button>
                </form>
              )}
              <button
                type="button"
                onClick={() => {
                  onEdit([{ op_type: "mark_state", path, state: "unknown" }]);
                  setOpen(false);
                }}
                className="indic-script h-10 rounded-xl border border-earth-200 bg-white px-3 text-sm text-earth-600"
              >
                {t.dontKnow}
              </button>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

function Chip({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="indic-script min-h-10 rounded-xl border border-brand-200 bg-white px-3 text-sm font-semibold text-brand-800 hover:border-brand-600"
    >
      {label}
    </button>
  );
}
