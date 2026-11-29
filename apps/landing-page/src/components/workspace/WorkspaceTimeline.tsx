import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  ClipboardCheck,
  AlertCircle,
  HelpCircle,
  ListChecks,
  Loader2,
  Mic,
  PenLine,
  Pin,
  PinOff,
  Trash2,
} from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import type { FormSubmissionSummary } from "../../types/forms";
import type {
  ClarificationAnswerInput,
  ProcessingRunArtifact,
  WorkspaceListArtifact,
} from "../../types/workspace";
import { ClarificationPromptCard } from "./ClarificationPromptCard";

interface WorkspaceTimelineProps {
  runs: ProcessingRunArtifact[];
  lists: WorkspaceListArtifact[];
  labels: LocalizedLabels;
  isClarifying: boolean;
  onOpenList: (listId: string) => void;
  onSubmitClarification: (
    runId: string,
    answers: ClarificationAnswerInput[],
  ) => Promise<void>;
  onCancelRun: (runId: string) => Promise<void>;
  /** Remove a voice entry (and its audio) from the timeline; lists are kept. */
  onDeleteRun: (runId: string) => Promise<void>;
  /** Voice-filled forms in this workspace (one card each). */
  forms?: FormSubmissionSummary[];
  onOpenForm?: (submissionId: string) => void;
  onDeleteForm?: (submissionId: string) => Promise<void>;
  /** Delete a list together with the voice entries that created or changed it. */
  onDeleteList: (listId: string, runIds: string[]) => Promise<void>;
  /** Lets follow-up questions be answered by speaking. */
  voiceAnswer?: { token: string; workspaceId: string };
  /** Pinned lists/forms ("list:<id>" / "form:<id>"), newest pin first; shown above the days. */
  pinnedKeys?: string[];
  onTogglePin?: (
    itemType: "list" | "form",
    itemId: string,
    pinned: boolean,
  ) => void;
}

/**
 * One card per list (positioned at its last change), plus standalone cards for voice
 * entries that did not change a list: questions, failures, and "nothing to change".
 */
type TimelineEntry =
  | {
      key: string;
      at: string;
      kind: "list";
      list: WorkspaceListArtifact;
      /** Successful voice entries for this list, newest first. */
      voiceRuns: ProcessingRunArtifact[];
    }
  | { key: string; at: string; kind: "run"; run: ProcessingRunArtifact }
  | { key: string; at: string; kind: "form"; form: FormSubmissionSummary };

function formatItem(item: {
  name: string;
  quantity: string | null;
  unit: string | null;
}) {
  const amount = [item.quantity, item.unit].filter(Boolean).join(" ");
  return amount ? `${item.name} ${amount}` : item.name;
}

function dayKey(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function isToday(iso: string): boolean {
  return dayKey(iso) === dayKey(new Date().toISOString());
}

function dayLabel(iso: string, labels: LocalizedLabels): string {
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  if (isToday(iso)) return labels.t.today;
  if (dayKey(iso) === dayKey(yesterday.toISOString()))
    return labels.t.yesterday;
  return new Date(iso).toLocaleDateString(labels.locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function timeLabel(iso: string, locale: string): string {
  return new Date(iso).toLocaleTimeString(locale, {
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Time only for today, otherwise date and time. */
function whenLabel(iso: string, locale: string): string {
  if (isToday(iso)) return timeLabel(iso, locale);
  return new Date(iso).toLocaleString(locale, {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

function buildEntries(
  runs: ProcessingRunArtifact[],
  lists: WorkspaceListArtifact[],
  forms: FormSubmissionSummary[],
): TimelineEntry[] {
  const runsByList = new Map<string, ProcessingRunArtifact[]>();
  for (const run of runs) {
    if (run.status === "applied" && run.applied_list_id) {
      const bucket = runsByList.get(run.applied_list_id) ?? [];
      bucket.push(run);
      runsByList.set(run.applied_list_id, bucket);
    }
  }

  const entries: TimelineEntry[] = lists.map((list) => ({
    key: `list-${list.list_id}`,
    at: list.updated_at,
    kind: "list" as const,
    list,
    voiceRuns: (runsByList.get(list.list_id) ?? []).sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    ),
  }));

  for (const run of runs) {
    // Applied runs are summarized on their list's card; cancelled ones are dropped.
    if (run.status === "applied" || run.status === "cancelled") continue;
    entries.push({ key: run.run_id, at: run.created_at, kind: "run", run });
  }

  for (const form of forms) {
    entries.push({
      key: `form-${form.submission_id}`,
      at: form.updated_at,
      kind: "form",
      form,
    });
  }

  // Newest first: whatever was created or edited most recently (today) sits at the top.
  return entries.sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime(),
  );
}

function TranscriptLine({ text }: { text: string }) {
  if (!text) return null;
  return (
    <p className="indic-script mt-2 flex items-start gap-1.5 text-sm text-earth-500">
      <Mic
        className="mt-0.5 h-4 w-4 shrink-0 text-earth-400"
        aria-hidden="true"
      />
      <span className="line-clamp-2">&ldquo;{text}&rdquo;</span>
    </p>
  );
}

function ItemPreview({
  list,
  labels,
}: {
  list: WorkspaceListArtifact;
  labels: LocalizedLabels;
}) {
  const items = list.categories.flatMap((c) => c.items);
  if (items.length === 0) return null;
  const shown = items.slice(0, 6);
  return (
    <div className="mt-2.5 flex flex-wrap gap-1.5">
      {shown.map((item) => (
        <span
          key={item.item_id}
          className={`indic-script rounded-full px-2.5 py-1 text-[13px] ${
 item.checked
              ? "bg-earth-100 text-earth-400 line-through"
              : "bg-earth-100 text-earth-800"
          }`}
        >
          {formatItem(item)}
        </span>
      ))}
      {items.length > shown.length && (
        <span className="rounded-full bg-earth-100 px-2.5 py-1 text-[13px] text-earth-600">
          +{items.length - shown.length} {labels.t.items}
        </span>
      )}
    </div>
  );
}

export function WorkspaceTimeline({
  runs,
  lists,
  labels,
  isClarifying,
  onOpenList,
  onSubmitClarification,
  onCancelRun,
  onDeleteRun,
  onDeleteList,
  voiceAnswer,
  forms = [],
  onOpenForm,
  onDeleteForm,
  pinnedKeys = [],
  onTogglePin,
}: WorkspaceTimelineProps) {
  const allEntries = useMemo(
    () => buildEntries(runs, lists, forms),
    [runs, lists, forms],
  );
  // Pinned items leave the day-by-day timeline and sit in their own block at the top.
  const pinKey = (entry: TimelineEntry) =>
    entry.kind === "list"
      ? `list:${entry.list.list_id}`
      : entry.kind === "form"
        ? `form:${entry.form.submission_id}`
        : null;
  const pinnedSet = useMemo(() => new Set(pinnedKeys), [pinnedKeys]);
  const pinnedEntries = useMemo(() => {
    const byKey = new Map(allEntries.map((e) => [pinKey(e), e] as const));
    return pinnedKeys
      .map((k) => byKey.get(k))
      .filter((e): e is TimelineEntry => Boolean(e));
  }, [allEntries, pinnedKeys]);
  const entries = useMemo(
    () => allEntries.filter((e) => !pinnedSet.has(pinKey(e) ?? "")),
    [allEntries, pinnedSet],
  );
  const shownCount = useRef<number | null>(null);

  // When something new appears (a list made by voice, a form started), bring the top into
  // view so the person sees it. The first render keeps the page where it is.
  useEffect(() => {
    if (shownCount.current !== null && entries.length > shownCount.current) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
    shownCount.current = entries.length;
  }, [entries.length]);

  if (allEntries.length === 0) {
    return (
      <div className="flex flex-col items-center px-6 py-16 text-center">
        <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-50 text-brand-600">
          <Mic className="h-8 w-8" />
        </span>
        <h2 className="indic-script mt-4 text-xl font-bold text-earth-900">
          {labels.t.emptyTitle}
        </h2>
        <p className="indic-script mt-2 max-w-sm text-base text-earth-500">
          {labels.t.emptyBody}
        </p>
      </div>
    );
  }

  const pinControl = (entry: TimelineEntry) => {
    if (!onTogglePin || entry.kind === "run") return undefined;
    const type = entry.kind;
    const id =
      entry.kind === "list" ? entry.list.list_id : entry.form.submission_id;
    const isPinned = pinnedSet.has(`${type}:${id}`);
    return {
      pinned: isPinned,
      onToggle: () => onTogglePin(type, id, !isPinned),
    };
  };

  const renderEntry = (entry: TimelineEntry) =>
    entry.kind === "form" ? (
      <Deletable
        pin={pinControl(entry)}
        labels={labels}
        question={labels.t.deleteEntry}
        onDelete={() =>
          onDeleteForm?.(entry.form.submission_id) ?? Promise.resolve()
        }
      >
        <FormCard
          form={entry.form}
          labels={labels}
          onOpen={() => onOpenForm?.(entry.form.submission_id)}
        />
      </Deletable>
    ) : entry.kind === "list" ? (
      <Deletable
        pin={pinControl(entry)}
        labels={labels}
        question={labels.t.deleteList}
        onDelete={() =>
          onDeleteList(
            entry.list.list_id,
            entry.voiceRuns.map((run) => run.run_id),
          )
        }
      >
        <ListCard
          list={entry.list}
          latestVoice={entry.voiceRuns[0]}
          labels={labels}
          onOpen={() => onOpenList(entry.list.list_id)}
        />
      </Deletable>
    ) : (
      <Deletable
        labels={labels}
        hidden={entry.run.status === "running"}
        question={labels.t.deleteEntry}
        onDelete={() => onDeleteRun(entry.run.run_id)}
      >
        <RunCard
          run={entry.run}
          labels={labels}
          voiceAnswer={voiceAnswer}
          isClarifying={isClarifying}
          onSubmitClarification={onSubmitClarification}
          onCancelRun={onCancelRun}
        />
      </Deletable>
    );

  let lastDay = "";
  return (
    <div>
      {pinnedEntries.length > 0 && (
        <section aria-label={labels.t.pinned} className="mb-2">
          <p className="indic-script my-3 flex items-center justify-center gap-1.5 text-xs font-semibold text-haldi-700">
            <Pin className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            {labels.t.pinned}
          </p>
          <ol className="space-y-3">
            {pinnedEntries.map((entry) => (
              <li key={`pinned-${entry.key}`}>{renderEntry(entry)}</li>
            ))}
          </ol>
        </section>
      )}
      <ol className="space-y-3" aria-label="Workspace timeline">
        {entries.map((entry) => {
          const showDay = dayKey(entry.at) !== lastDay;
          lastDay = dayKey(entry.at);
          return (
            <li key={entry.key}>
              {showDay && (
                <p className="indic-script my-4 text-center text-xs font-medium text-earth-400">
                  {dayLabel(entry.at, labels)}
                </p>
              )}
              {renderEntry(entry)}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function FormCard({
  form,
  labels,
  onOpen,
}: {
  form: FormSubmissionSummary;
  labels: LocalizedLabels;
  onOpen: () => void;
}) {
  const { t, locale } = labels;
  const submitted = form.status === "submitted";
  return (
    <button
      type="button"
      onClick={onOpen}
      className="block w-full rounded-2xl border border-earth-200 bg-white p-4 text-left transition-colors hover:border-brand-200 hover:bg-brand-50/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
    >
      <div className="flex items-start gap-3 pr-20">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-leaf-50 text-leaf-700">
          <ClipboardCheck className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="indic-script text-xs font-medium text-earth-500">
            {form.template_title ?? t.form}
            {submitted ? ` · ${t.submitted}` : ""}
          </p>
          <p className="indic-script truncate text-base font-bold text-earth-900">
            {form.title}
          </p>
          <p className="indic-script mt-0.5 text-xs text-earth-400">
            {t.updatedAt} {whenLabel(form.updated_at, locale)}
          </p>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-earth-100">
          <div
            className={`h-full rounded-full ${submitted ? "bg-leaf-500" : "bg-brand-600"}`}
            style={{ width: `${form.completion_pct}%` }}
          />
        </div>
        <span className="text-xs font-semibold text-earth-600">
          {form.completion_pct}%
        </span>
        {!submitted && form.issue_count > 0 && (
          <span className="indic-script rounded-full bg-haldi-50 px-2 py-0.5 text-[11px] font-medium text-haldi-800">
            {form.issue_count} {t.tagConflict}
          </span>
        )}
      </div>
    </button>
  );
}

function ListCard({
  list,
  latestVoice,
  labels,
  onOpen,
}: {
  list: WorkspaceListArtifact;
  latestVoice: ProcessingRunArtifact | undefined;
  labels: LocalizedLabels;
  onOpen: () => void;
}) {
  const { t, locale } = labels;
  const wasChanged = list.revision > 1;
  const madeByVoice = Boolean(latestVoice);

  return (
    <button
      type="button"
      onClick={onOpen}
      className="block w-full rounded-2xl border border-earth-200 bg-white p-4 text-left transition-colors hover:border-brand-200 hover:bg-brand-50/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
    >
      <div className="flex items-start gap-3 pr-20">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
          {madeByVoice ? (
            <ListChecks className="h-5 w-5" />
          ) : (
            <PenLine className="h-5 w-5" />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <p className="indic-script text-xs font-medium text-earth-500">
            {wasChanged ? t.updated : madeByVoice ? t.created : t.typed}
          </p>
          <p className="indic-script truncate text-base font-bold text-earth-900">
            {list.title}
          </p>
          <p className="indic-script mt-0.5 text-xs text-earth-400">
            {t.createdAt} {whenLabel(list.created_at, locale)}
            {wasChanged && (
              <>
                {" · "}
                {t.updatedAt} {whenLabel(list.updated_at, locale)}
              </>
            )}
          </p>
        </div>
      </div>
      {latestVoice && <TranscriptLine text={latestVoice.pinned_transcript} />}
      <ItemPreview list={list} labels={labels} />
    </button>
  );
}

function RunCard({
  run,
  labels,
  isClarifying,
  onSubmitClarification,
  onCancelRun,
  voiceAnswer,
}: {
  run: ProcessingRunArtifact;
  labels: LocalizedLabels;
  voiceAnswer?: { token: string; workspaceId: string };
  isClarifying: boolean;
  onSubmitClarification: (
    runId: string,
    answers: ClarificationAnswerInput[],
  ) => Promise<void>;
  onCancelRun: (runId: string) => Promise<void>;
}) {
  const time = timeLabel(run.created_at, labels.locale);

  if (run.status === "awaiting_clarification") {
    return (
      <div className="rounded-2xl border border-haldi-200 bg-haldi-50/60 p-4">
        <div className="flex items-center justify-between gap-2 pr-10">
          <p className="indic-script flex items-center gap-2 text-base font-semibold text-haldi-900">
            <HelpCircle className="h-5 w-5" aria-hidden="true" />
            {labels.t.needsAnswer}
          </p>
          <span className="text-xs text-haldi-800/70">{time}</span>
        </div>
        <TranscriptLine text={run.pinned_transcript} />
        <ClarificationPromptCard
          key={`${run.run_id}-${run.clarification_round}`}
          run={run}
          labels={labels}
          voiceAnswer={voiceAnswer}
          isSubmitting={isClarifying}
          onSubmitAnswers={onSubmitClarification}
          onCancelRun={onCancelRun}
        />
      </div>
    );
  }

  if (run.status === "running") {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-earth-200 bg-white p-4 text-sm text-earth-600">
        <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
        <span className="indic-script">{labels.t.working}</span>
      </div>
    );
  }

  const isNoChange = run.status === "no_op";
  return (
    <div
      className={`rounded-2xl border p-4 ${
 isNoChange
          ? "border-earth-200 bg-white"
          : "border-sindoor-200 bg-sindoor-50/50"
      }`}
    >
      <div className="flex items-center justify-between gap-2 pr-10">
        <p
          className={`indic-script flex items-center gap-2 text-sm font-semibold ${
 isNoChange ? "text-earth-600" : "text-sindoor-800"
          }`}
        >
          <AlertCircle className="h-4 w-4" aria-hidden="true" />
          {isNoChange ? labels.t.noChange : labels.t.failed}
        </p>
        <span className="text-xs text-earth-400">{time}</span>
      </div>
      <TranscriptLine text={run.pinned_transcript} />
    </div>
  );
}

/** Corner delete button with an inline yes/no confirmation under the card. */
function Deletable({
  labels,
  question,
  hidden = false,
  onDelete,
  pin,
  children,
}: {
  labels: LocalizedLabels;
  question: string;
  hidden?: boolean;
  onDelete: () => Promise<void>;
  pin?: { pinned: boolean; onToggle: () => void };
  children: ReactNode;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  return (
    <div className="relative">
      {children}
      {pin && (
        <button
          type="button"
          onClick={pin.onToggle}
          aria-pressed={pin.pinned}
          aria-label={pin.pinned ? labels.t.unpin : labels.t.pin}
          title={pin.pinned ? labels.t.unpin : labels.t.pin}
          className={`absolute right-12 top-2 flex h-10 w-10 items-center justify-center rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-haldi-400 ${
 pin.pinned
              ? "text-haldi-600 hover:bg-haldi-50"
              : "text-earth-400 hover:bg-haldi-50 hover:text-haldi-600"
          }`}
        >
          {pin.pinned ? (
            <PinOff className="h-4.5 w-4.5" />
          ) : (
            <Pin className="h-4.5 w-4.5" />
          )}
        </button>
      )}
      {!hidden && (
        <button
          type="button"
          onClick={() => setConfirming(true)}
          aria-label={labels.t.delete}
          title={labels.t.delete}
          className="absolute right-2 top-2 flex h-10 w-10 items-center justify-center rounded-full text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sindoor-400"
        >
          <Trash2 className="h-4.5 w-4.5" />
        </button>
      )}
      {confirming && (
        <div
          role="alertdialog"
          aria-label={question}
          className="mt-2 flex flex-wrap items-center justify-end gap-2 rounded-2xl border border-sindoor-200 bg-sindoor-50 px-3 py-2"
        >
          <span className="indic-script mr-auto text-sm font-medium text-sindoor-900">
            {question}
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => setConfirming(false)}
            className="indic-script h-10 rounded-xl border border-earth-200 bg-white px-4 text-sm font-medium text-earth-700 hover:bg-earth-50"
          >
            {labels.t.cancel}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await onDelete();
              } finally {
                setBusy(false);
                setConfirming(false);
              }
            }}
            className="indic-script inline-flex h-10 items-center gap-1.5 rounded-xl bg-sindoor-600 px-4 text-sm font-semibold text-white hover:bg-sindoor-700 disabled:opacity-60"
          >
            {busy ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Trash2 className="h-4 w-4" />
            )}
            {labels.t.delete}
          </button>
        </div>
      )}
    </div>
  );
}
