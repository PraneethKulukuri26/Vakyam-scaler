import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CalendarDays,
  Check,
  Clock,
  Copy,
  Keyboard,
  Loader2,
  MessageCircle,
  Mic,
  Phone,
  Search,
  Share2,
  Square,
  Trash2,
  Undo2,
} from "lucide-react";
import type { KhataLabels } from "../../data/khataLabels";
import { itemLine, rupees } from "../../data/khataLabels";
import { ApiError } from "../../services/authApi";
import {
  apiGetKhata,
  apiGetKhataCustomer,
  apiKhataAddEntry,
  apiKhataAnswer,
  apiKhataDeleteCustomer,
  apiKhataDeleteEntry,
  apiKhataLog,
  apiKhataSpeak,
  apiKhataUndo,
  apiKhataUpdateCustomer,
  type KhataRunResult,
} from "../../services/khataApi";
import {
  apiDeleteRecording,
  apiTranscribeRecording,
  apiUploadWorkspaceRecording,
} from "../../services/workspaceApi";
import type { RecordingAttemptItem } from "../../types/workspace";
import type {
  EntryKind,
  KhataBook,
  KhataCustomerDetail,
  KhataDayLog,
  KhataItem,
  KhataRun,
} from "../../types/khata";
import { newIdempotencyKey } from "../../utils/formView";
import {
  startWavRecorder,
  type ActiveWavRecorder,
} from "../../utils/wavRecorder";
import { Sheet } from "../workspace/Sheet";
import { CustomerLinkCard } from "./CustomerLinkCard";
import { CustomerStatement } from "./CustomerStatement";

interface CreditBookSheetProps {
  open: boolean;
  token: string;
  workspaceId: string;
  locale: string;
  kl: KhataLabels;
  /** Shop / workspace name printed on shared statements. */
  shopName: string;
  onClose: () => void;
  /** Keeps the workspace summary card in sync. */
  onBookChange?: (book: KhataBook) => void;
}

function balanceTone(paise: number) {
  if (paise > 0) return "text-sindoor-600";
  if (paise < 0) return "text-leaf-600";
  return "text-earth-500";
}

function whenText(iso: string, locale: string) {
  const d = new Date(iso);
  const sameDay = d.toDateString() === new Date().toDateString();
  return sameDay
    ? d.toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit" })
    : d.toLocaleString(locale, {
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
      });
}

export function CreditBookSheet({
  open,
  token,
  workspaceId,
  locale,
  kl,
  shopName,
  onClose,
  onBookChange,
}: CreditBookSheetProps) {
  const [book, setBook] = useState<KhataBook | null>(null);
  const [detail, setDetail] = useState<KhataCustomerDetail | null>(null);
  const [result, setResult] = useState<KhataRun | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [typing, setTyping] = useState(false);
  const [text, setText] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [tab, setTab] = useState<"customers" | "log">("customers");
  const [logDate, setLogDate] = useState<string | null>(null);
  const [log, setLog] = useState<KhataDayLog | null>(null);
  const [sharing, setSharing] = useState(false);
  const recorderRef = useRef<ActiveWavRecorder | null>(null);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  const applyBook = useCallback(
    (next: KhataBook) => {
      setBook(next);
      onBookChange?.(next);
    },
    [onBookChange],
  );

  useEffect(() => {
    if (!open) return;
    setError("");
    apiGetKhata(token, workspaceId)
      .then(applyBook)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : kl.failed),
      );
  }, [open, token, workspaceId, applyBook, kl.failed]);

  useEffect(() => () => void recorderRef.current?.stop().catch(() => {}), []);

  // The day log reloads when opened, when the day changes, and after every change to the book.
  useEffect(() => {
    if (!open || tab !== "log") return;
    let active = true;
    apiKhataLog(token, workspaceId, logDate ?? undefined)
      .then((next) => {
        if (active) setLog(next);
      })
      .catch((err) => {
        if (active) setError(err instanceof ApiError ? err.message : kl.failed);
      });
    return () => {
      active = false;
    };
  }, [open, tab, logDate, book, token, workspaceId, kl.failed]);

  const fail = (err: unknown) =>
    setError(err instanceof ApiError ? err.message : kl.failed);

  const afterRun = (res: KhataRunResult) => {
    applyBook(res.book);
    setResult(res.run);
    setAnswers({});
    if (detail) {
      const still = res.book.customers.some(
        (c) => c.customer_id === detail.customer.customer_id,
      );
      if (still) {
        void apiGetKhataCustomer(
          token,
          workspaceId,
          detail.customer.customer_id,
        )
          .then(setDetail)
          .catch(() => {});
      } else {
        setDetail(null);
      }
    }
  };

  const speakText = async (value: string) => {
    setBusy("speak");
    setError("");
    try {
      afterRun(
        await apiKhataSpeak(token, workspaceId, {
          idempotency_key: newIdempotencyKey("khata"),
          text: value,
        }),
      );
      setText("");
      setTyping(false);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  };

  const sendRecording = async (blob: Blob, filename: string) => {
    if (blob.size <= 44) return;
    setBusy("speak");
    setError("");
    try {
      const upload = await apiUploadWorkspaceRecording(
        token,
        workspaceId,
        blob,
        filename,
        {
          autoTranscribe: true,
          autoDetectLanguage: true,
          mode: "codemix",
        },
      );
      const recordingId = upload.recording.recording_id;
      const ok = (a: RecordingAttemptItem | null | undefined) =>
        !!a && a.status === "succeeded" && !!a.transcript;
      let attempt = upload.latest_transcription;
      // Speech service dropped the connection without answering: retry once.
      // (Timeouts are not retried; they already took up to a minute.)
      if (
        !ok(attempt) &&
        upload.deferred_transcription_error?.code === "PROVIDER_UNAVAILABLE_ERROR"
      ) {
        try {
          const again = await apiTranscribeRecording(token, recordingId, {
            autoDetectLanguage: true,
            mode: "codemix",
          });
          attempt = [...again.attempts].reverse().find(ok) ?? attempt;
        } catch {
          // fall through to the busy message below
        }
      }
      if (!attempt || !ok(attempt)) {
        void apiDeleteRecording(token, recordingId).catch(() => {});
        const deferred = upload.deferred_transcription_error;
        setError(
          deferred?.code === "SPEECH_KEY_NOT_SET"
            ? deferred.message
            : deferred
              ? kl.voiceBusy
              : kl.failed,
        );
        return;
      }
      afterRun(
        await apiKhataSpeak(token, workspaceId, {
          idempotency_key: newIdempotencyKey("khata"),
          recording_id: recordingId,
          transcription_attempt_id: attempt.attempt_id,
        }),
      );
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  };

  const toggleRecording = async () => {
    const active = recorderRef.current;
    if (active) {
      recorderRef.current = null;
      setRecording(false);
      const res = await active.stop();
      void sendRecording(res.blob, res.filename);
      return;
    }
    setError("");
    try {
      recorderRef.current = await startWavRecorder({
        onProgress: (ms) => setElapsed(ms),
        onAutoStop: (res) => {
          recorderRef.current = null;
          setRecording(false);
          void sendRecording(res.blob, res.filename);
        },
      });
      setElapsed(0);
      setRecording(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : kl.failed);
    }
  };

  const openCustomer = async (customerId: string) => {
    setBusy(`open-${customerId}`);
    try {
      setDetail(await apiGetKhataCustomer(token, workspaceId, customerId));
      setResult(null); // the last voice result belongs to the main page, not this customer
      setError("");
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  };

  const refreshBook = () =>
    apiGetKhata(token, workspaceId)
      .then(applyBook)
      .catch(() => {});

  const customers = useMemo(() => {
    const list = book?.customers ?? [];
    const q = search.trim().toLowerCase();
    const filtered = q
      ? list.filter(
          (c) =>
            c.name.toLowerCase().includes(q) || (c.phone ?? "").includes(q),
        )
      : list;
    // Who owes most first; settled and advance after.
    return [...filtered].sort((a, b) => b.balance_paise - a.balance_paise);
  }, [book, search]);

  if (!open) return null;

  const speakBlock = (
    <div className="rounded-2xl border border-earth-200 bg-white p-4">
      <button
        type="button"
        disabled={busy === "speak"}
        onClick={() => void toggleRecording()}
        className={`flex h-16 w-full items-center justify-center gap-3 rounded-full text-white transition-transform active:scale-[0.98] disabled:opacity-70 ${recording ? "bg-sindoor-600" : "bg-brand-600"}`}
      >
        {busy === "speak" ? (
          <Loader2 className="h-6 w-6 animate-spin" />
        ) : recording ? (
          <Square className="h-5 w-5 fill-current" />
        ) : (
          <Mic className="h-7 w-7" />
        )}
        <span className="indic-script text-lg font-bold">
          {busy === "speak"
            ? kl.working
            : recording
              ? `${kl.listening} · ${Math.ceil(elapsed / 1000)}s`
              : kl.speak}
        </span>
      </button>
      {!recording && busy !== "speak" && (
        <>
          <p className="indic-script mt-2 text-center text-sm text-earth-600">
            {kl.speakHint}
          </p>
          <p className="indic-script mt-0.5 text-center text-xs text-earth-400">
            {kl.example}
          </p>
          {typing ? (
            <form
              className="mt-3 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (text.trim()) void speakText(text.trim());
              }}
            >
              <input
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={kl.typePlaceholder}
                className="indic-script min-w-0 flex-1 rounded-xl border border-earth-200 bg-white px-3 text-sm focus:border-brand-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={!text.trim()}
                className="indic-script h-11 rounded-xl bg-earth-900 px-4 text-sm font-bold text-white disabled:opacity-40"
              >
                {kl.send}
              </button>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => setTyping(true)}
              className="indic-script mx-auto mt-2 flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:underline"
            >
              <Keyboard className="h-4 w-4" />
              {kl.typeInstead}
            </button>
          )}
        </>
      )}
    </div>
  );

  const resultCard = result && (
    <ResultCard
      run={result}
      kl={kl}
      locale={locale}
      answers={answers}
      busy={busy}
      onAnswer={(qid, value) =>
        setAnswers((prev) => ({ ...prev, [qid]: value }))
      }
      onSubmitAnswers={async () => {
        setBusy("answer");
        try {
          afterRun(
            await apiKhataAnswer(
              token,
              workspaceId,
              result.run_id,
              result.questions.map((q) => ({
                question_id: q.id,
                value: answers[q.id] ?? "",
              })),
            ),
          );
        } catch (err) {
          fail(err);
        } finally {
          setBusy(null);
        }
      }}
      onUndo={async () => {
        setBusy("undo");
        try {
          afterRun(await apiKhataUndo(token, workspaceId, result.run_id));
        } catch (err) {
          fail(err);
        } finally {
          setBusy(null);
        }
      }}
      onDismiss={() => setResult(null)}
    />
  );

  if (detail && sharing) {
    return (
      <Sheet
        open
        title={kl.shareDetails}
        subtitle={detail.customer.name}
        onClose={onClose}
        onBack={() => setSharing(false)}
      >
        <CustomerStatement
          detail={detail}
          shopName={shopName}
          kl={kl}
          locale={locale}
        />
      </Sheet>
    );
  }

  if (detail) {
    return (
      <Sheet
        open
        title={detail.customer.name}
        subtitle={kl.title}
        onClose={onClose}
        onBack={() => {
          setDetail(null);
          setSharing(false);
        }}
      >
        <CustomerView
          detail={detail}
          kl={kl}
          locale={locale}
          busy={busy}
          speakBlock={speakBlock}
          resultCard={resultCard}
          error={error}
          onShare={() => setSharing(true)}
          linkCard={
            <CustomerLinkCard
              token={token}
              workspaceId={workspaceId}
              customer={detail.customer}
              shopName={shopName}
              kl={kl}
            />
          }
          onAdd={async (kind, amount, items) => {
            setBusy("add");
            setError("");
            try {
              setDetail(
                await apiKhataAddEntry(token, workspaceId, {
                  kind,
                  amount,
                  customer_id: detail.customer.customer_id,
                  description: items || undefined,
                }),
              );
              void refreshBook();
              return true;
            } catch (err) {
              fail(err);
              return false;
            } finally {
              setBusy(null);
            }
          }}
          onDeleteEntry={async (entryId) => {
            setBusy(`del-${entryId}`);
            try {
              setDetail(await apiKhataDeleteEntry(token, workspaceId, entryId));
              void refreshBook();
            } catch (err) {
              fail(err);
            } finally {
              setBusy(null);
            }
          }}
          onSavePhone={async (phone) => {
            setBusy("phone");
            setError("");
            try {
              setDetail(
                await apiKhataUpdateCustomer(
                  token,
                  workspaceId,
                  detail.customer.customer_id,
                  { phone },
                ),
              );
              void refreshBook();
              return true;
            } catch (err) {
              fail(err);
              return false;
            } finally {
              setBusy(null);
            }
          }}
          onDeleteCustomer={async () => {
            if (!window.confirm(kl.confirmDeleteCustomer)) return;
            try {
              await apiKhataDeleteCustomer(
                token,
                workspaceId,
                detail.customer.customer_id,
              );
              setDetail(null);
              void refreshBook();
            } catch (err) {
              fail(err);
            }
          }}
        />
      </Sheet>
    );
  }

  const totals = book?.totals;
  return (
    <Sheet open title={kl.title} subtitle={kl.hint} onClose={onClose}>
      <div className="space-y-4">
        {totals && (
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl bg-sindoor-50 p-4">
              <p className="indic-script text-xs font-semibold text-sindoor-700">
                {kl.toReceive}
              </p>
              <p className="mt-1 text-2xl font-bold text-sindoor-700">
                {rupees(totals.outstanding_paise)}
              </p>
              <p className="indic-script text-xs text-sindoor-700/80">
                {totals.customers_owing} {kl.people}
                {totals.overdue_count > 0 &&
                  ` · ${totals.overdue_count} ${kl.overdue}`}
              </p>
            </div>
            <div className="rounded-2xl bg-earth-50 p-4 text-sm">
              <p className="indic-script flex items-center justify-between gap-2 text-earth-600">
                <span>{kl.todayGiven}</span>
                <span className="font-bold text-earth-900">
                  {rupees(totals.today_credit_paise)}
                </span>
              </p>
              <p className="indic-script mt-2 flex items-center justify-between gap-2 text-earth-600">
                <span>{kl.todayReceived}</span>
                <span className="font-bold text-leaf-700">
                  {rupees(totals.today_payment_paise)}
                </span>
              </p>
              {totals.advance_paise > 0 && (
                <p className="indic-script mt-2 flex items-center justify-between gap-2 text-earth-600">
                  <span>{kl.advance}</span>
                  <span className="font-bold text-leaf-700">
                    {rupees(totals.advance_paise)}
                  </span>
                </p>
              )}
            </div>
          </div>
        )}

        {speakBlock}
        {resultCard}
        {error && (
          <p className="indic-script rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">
            {error}
          </p>
        )}

        <div
          className="grid grid-cols-2 rounded-xl bg-earth-100 p-1"
          role="tablist"
        >
          {(["customers", "log"] as const).map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`indic-script flex h-10 items-center justify-center gap-1.5 rounded-lg text-sm font-semibold ${tab === key ? "bg-white text-earth-900 shadow-sm" : "text-earth-500"}`}
            >
              {key === "log" && <CalendarDays className="h-4 w-4" />}
              {key === "customers" ? kl.customersTab : kl.logTab}
            </button>
          ))}
        </div>

        {tab === "log" && (
          <DayLogView
            log={log}
            kl={kl}
            locale={locale}
            onPickDate={(d) => setLogDate(d)}
            onOpenCustomer={(cid) => void openCustomer(cid)}
          />
        )}

        {tab === "customers" && book && book.customers.length > 5 && (
          <label className="flex items-center gap-2 rounded-xl border border-earth-200 bg-white px-3">
            <Search className="h-4 w-4 text-earth-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={kl.search}
              className="indic-script h-11 min-w-0 flex-1 bg-transparent text-sm focus:outline-none"
            />
          </label>
        )}

        {tab === "customers" && book && book.customers.length === 0 && (
          <p className="indic-script rounded-2xl border border-dashed border-earth-300 p-5 text-center text-sm text-earth-500">
            {kl.noCustomers}
          </p>
        )}

        <ul className={`space-y-2 ${tab === "customers" ? "" : "hidden"}`}>
          {customers.map((c) => (
            <li key={c.customer_id}>
              <button
                type="button"
                onClick={() => void openCustomer(c.customer_id)}
                className="flex w-full items-center gap-3 rounded-2xl border border-earth-200 bg-white p-3 text-left hover:border-brand-300"
              >
                <span className="indic-script flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-50 text-lg font-bold text-brand-600">
                  {busy === `open-${c.customer_id}` ? (
                    <Loader2 className="h-5 w-5 animate-spin" />
                  ) : (
                    c.name.slice(0, 1)
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="indic-script block truncate text-base font-bold text-earth-900">
                    {c.name}
                  </span>
                  <span className="indic-script flex items-center gap-1.5 text-xs text-earth-500">
                    {c.last_entry_at ? whenText(c.last_entry_at, locale) : ""}
                    {c.overdue && (
                      <span className="flex items-center gap-0.5 rounded-full bg-haldi-100 px-1.5 py-0.5 font-semibold text-haldi-800">
                        <AlertTriangle className="h-3 w-3" />
                        {kl.overdue}
                      </span>
                    )}
                  </span>
                </span>
                <span className="text-right">
                  <span
                    className={`block text-lg font-bold ${balanceTone(c.balance_paise)}`}
                  >
                    {rupees(Math.abs(c.balance_paise))}
                  </span>
                  <span className="indic-script block text-[11px] text-earth-400">
                    {c.balance_paise > 0
                      ? kl.owes
                      : c.balance_paise < 0
                        ? kl.hasAdvance
                        : kl.settled}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </Sheet>
  );
}

function ResultCard({
  run,
  kl,
  locale,
  answers,
  busy,
  onAnswer,
  onSubmitAnswers,
  onUndo,
  onDismiss,
}: {
  run: KhataRun;
  kl: KhataLabels;
  locale: string;
  answers: Record<string, string>;
  busy: string | null;
  onAnswer: (questionId: string, value: string) => void;
  onSubmitAnswers: () => void;
  onUndo: () => void;
  onDismiss: () => void;
}) {
  const awaiting = run.status === "awaiting";
  const answerable = run.questions.filter((q) => q.kind !== "speak");
  const ready = answerable.every((q) => (answers[q.id] ?? "").trim());
  return (
    <div
      role="status"
      className={`rounded-2xl border p-4 ${awaiting ? "border-haldi-200 bg-haldi-50" : run.status === "applied" ? "border-leaf-200 bg-leaf-50/60" : "border-earth-200 bg-white"}`}
    >
      <p className="indic-script flex items-start gap-1.5 text-sm text-earth-600">
        <Mic className="mt-0.5 h-4 w-4 shrink-0 text-earth-400" />
        <span className="line-clamp-3">&ldquo;{run.transcript}&rdquo;</span>
      </p>

      {run.changes.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {run.changes.map((ch, i) => (
            <li
              key={`${ch.customer_id}-${i}`}
              className="indic-script flex flex-wrap items-baseline gap-x-2 text-[15px]"
            >
              <span className="font-bold text-earth-900">
                {ch.customer_name}
              </span>
              {ch.type === "phone_set" ? (
                <span className="text-earth-600">
                  {kl.phoneSaved} …{(ch.to ?? "").slice(-4)}
                </span>
              ) : (
                <span
                  className={
                    ch.kind === "payment"
                      ? "font-semibold text-leaf-700"
                      : "font-semibold text-sindoor-600"
                  }
                >
                  {ch.kind === "payment" ? "−" : "+"}
                  {rupees(ch.amount_paise ?? 0)}{" "}
                  {ch.kind === "payment" ? kl.payment : kl.credit}
                  {ch.type === "entry_corrected" &&
                    ` (${kl.corrected}, ${rupees(ch.from_paise ?? 0)})`}
                  {ch.type === "entry_removed" && ` (${kl.removed})`}
                </span>
              )}
              {ch.description && !ch.items?.length && (
                <span className="text-sm text-earth-500">
                  · {ch.description}
                </span>
              )}
              {ch.new_customer && (
                <span className="rounded-full bg-brand-100 px-1.5 text-[11px] font-semibold text-brand-700">
                  {kl.newCustomer}
                </span>
              )}
              {ch.balance_paise !== null && ch.type !== "phone_set" && (
                <span className="ml-auto text-sm text-earth-600">
                  {kl.balanceNow}{" "}
                  <b className={balanceTone(ch.balance_paise)}>
                    {rupees(ch.balance_paise)}
                  </b>
                </span>
              )}
              {(ch.items?.length || ch.occurred_at) &&
              ch.type === "entry_added" ? (
                <ItemLines
                  items={ch.items ?? []}
                  when={ch.occurred_at}
                  locale={locale}
                />
              ) : null}
            </li>
          ))}
        </ul>
      )}

      {run.balances.length > 0 && (
        <ul className="mt-3 space-y-1">
          {run.balances.map((b) => (
            <li
              key={b.customer_id}
              className="indic-script flex justify-between text-[15px]"
            >
              <span className="font-semibold">{b.name}</span>
              <span className={`font-bold ${balanceTone(b.balance_paise)}`}>
                {rupees(b.balance_paise)}
              </span>
            </li>
          ))}
        </ul>
      )}

      {run.questions.map((q) => (
        <div key={q.id} className="mt-3">
          <p className="indic-script text-base font-bold text-haldi-900">
            {q.prompt}
          </p>
          {q.kind === "choose_customer" && (
            <div className="mt-2 flex flex-wrap gap-2">
              {q.options.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  onClick={() => onAnswer(q.id, o.value)}
                  className={`indic-script min-h-11 rounded-xl border px-3 text-sm font-medium ${answers[q.id] === o.value ? "border-brand-600 bg-brand-600 text-white" : "border-earth-200 bg-white text-earth-700"}`}
                >
                  {o.label}
                </button>
              ))}
            </div>
          )}
          {q.kind === "amount" && (
            <input
              inputMode="decimal"
              value={answers[q.id] ?? ""}
              onChange={(e) =>
                onAnswer(q.id, e.target.value.replace(/[^\d.]/g, ""))
              }
              placeholder={kl.amount}
              className="mt-2 h-12 w-40 rounded-xl border border-earth-200 bg-white px-3 text-lg font-bold focus:border-brand-500 focus:outline-none"
            />
          )}
        </div>
      ))}

      {!awaiting &&
        run.status !== "applied" &&
        run.changes.length === 0 &&
        run.balances.length === 0 && (
          <p className="indic-script mt-2 text-sm text-earth-500">
            {run.summary || kl.nothingChanged}
          </p>
        )}
      {run.rejected.length > 0 && (
        <p className="mt-2 text-xs text-haldi-800">{run.rejected.join(" ")}</p>
      )}

      <div className="mt-3 flex items-center justify-end gap-2">
        {awaiting && answerable.length > 0 && (
          <button
            type="button"
            disabled={!ready || busy === "answer"}
            onClick={onSubmitAnswers}
            className="indic-script inline-flex h-11 items-center gap-1.5 rounded-xl bg-brand-600 px-4 text-sm font-bold text-white disabled:opacity-50"
          >
            {busy === "answer" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Check className="h-4 w-4" />
            )}
            {kl.answer}
          </button>
        )}
        {run.status === "applied" && (
          <button
            type="button"
            disabled={busy === "undo"}
            onClick={onUndo}
            className="indic-script inline-flex h-11 items-center gap-1.5 rounded-xl border border-earth-200 bg-white px-4 text-sm font-semibold text-earth-700"
          >
            {busy === "undo" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Undo2 className="h-4 w-4" />
            )}
            {kl.undo}
          </button>
        )}
        {run.status === "undone" && (
          <span className="indic-script text-sm text-earth-500">
            {kl.undone}
          </span>
        )}
        <button
          type="button"
          onClick={onDismiss}
          className="h-11 px-2 text-sm text-earth-400"
          aria-label="Dismiss"
        >
          ✕
        </button>
      </div>
    </div>
  );
}

function CustomerView({
  detail,
  kl,
  locale,
  busy,
  speakBlock,
  resultCard,
  error,
  onAdd,
  onDeleteEntry,
  onSavePhone,
  onDeleteCustomer,
  onShare,
  linkCard,
}: {
  detail: KhataCustomerDetail;
  kl: KhataLabels;
  locale: string;
  busy: string | null;
  speakBlock: ReactNode;
  resultCard: ReactNode;
  error: string;
  onAdd: (kind: EntryKind, amount: string, items: string) => Promise<boolean>;
  onDeleteEntry: (entryId: string) => void;
  onSavePhone: (phone: string) => Promise<boolean>;
  onDeleteCustomer: () => void;
  onShare: () => void;
  linkCard: ReactNode;
}) {
  const { customer, entries, reminder_text } = detail;
  const [adding, setAdding] = useState<EntryKind | null>(null);
  const [amount, setAmount] = useState("");
  const [items, setItems] = useState("");
  const [phone, setPhone] = useState(customer.phone ?? "");
  const [editingPhone, setEditingPhone] = useState(false);
  const [copied, setCopied] = useState(false);

  const whatsappUrl = reminder_text
    ? `https://wa.me/${customer.phone ? `91${customer.phone}` : ""}?text=${encodeURIComponent(reminder_text)}`
    : null;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl bg-earth-50 p-4 text-center">
        <p
          className={`text-3xl font-bold ${balanceTone(customer.balance_paise)}`}
        >
          {rupees(Math.abs(customer.balance_paise))}
        </p>
        <p className="indic-script text-sm text-earth-500">
          {customer.balance_paise > 0
            ? kl.owes
            : customer.balance_paise < 0
              ? kl.hasAdvance
              : kl.settled}
          {customer.overdue && ` · ${kl.overdue}`}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          onClick={() => setAdding(adding === "payment" ? null : "payment")}
          className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl bg-leaf-600 text-base font-bold text-white"
        >
          <ArrowDownLeft className="h-5 w-5" />
          {kl.gotPayment}
        </button>
        <button
          type="button"
          onClick={() => setAdding(adding === "credit" ? null : "credit")}
          className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl bg-sindoor-600 text-base font-bold text-white"
        >
          <ArrowUpRight className="h-5 w-5" />
          {kl.giveCredit}
        </button>
      </div>

      <button
        type="button"
        onClick={onShare}
        disabled={entries.length === 0}
        className="indic-script flex h-12 w-full items-center justify-center gap-2 rounded-2xl border border-brand-200 bg-brand-50 text-base font-semibold text-brand-800 hover:bg-brand-100 disabled:opacity-50"
      >
        <Share2 className="h-5 w-5" />
        {kl.shareDetails}
      </button>

      {linkCard}

      {adding && (
        <form
          className="space-y-2 rounded-2xl border border-earth-200 bg-white p-3"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await onAdd(adding, amount, items)) {
              setAdding(null);
              setAmount("");
              setItems("");
            }
          }}
        >
          <input
            autoFocus
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))}
            placeholder={kl.amount}
            className="h-12 w-full rounded-xl border border-earth-200 px-3 text-lg font-bold focus:border-brand-500 focus:outline-none"
          />
          {adding === "credit" && (
            <input
              value={items}
              onChange={(e) => setItems(e.target.value)}
              placeholder={kl.itemsOptional}
              className="indic-script h-11 w-full rounded-xl border border-earth-200 px-3 text-sm focus:border-brand-500 focus:outline-none"
            />
          )}
          <button
            type="submit"
            disabled={!amount || busy === "add"}
            className="indic-script h-11 w-full rounded-xl bg-earth-900 text-sm font-bold text-white disabled:opacity-40"
          >
            {busy === "add" ? (
              <Loader2 className="mx-auto h-4 w-4 animate-spin" />
            ) : (
              kl.save
            )}
          </button>
        </form>
      )}

      {reminder_text && whatsappUrl && (
        <div className="rounded-2xl border border-leaf-200 bg-leaf-50/50 p-3">
          <p className="indic-script text-sm text-earth-700">{reminder_text}</p>
          <div className="mt-2 flex gap-2">
            <a
              href={whatsappUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="indic-script inline-flex h-11 flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#25D366] text-sm font-bold text-white"
            >
              <MessageCircle className="h-4 w-4" />
              {kl.remind}
            </a>
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(reminder_text);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                } catch {
                  /* clipboard blocked */
                }
              }}
              className="indic-script inline-flex h-11 items-center gap-1.5 rounded-xl border border-earth-200 bg-white px-3 text-sm"
            >
              {copied ? (
                <Check className="h-4 w-4" />
              ) : (
                <Copy className="h-4 w-4" />
              )}
              {copied ? kl.copied : kl.copy}
            </button>
          </div>
        </div>
      )}

      <div className="flex items-center gap-2 text-sm">
        <Phone className="h-4 w-4 text-earth-400" />
        {editingPhone || !customer.phone ? (
          <form
            className="flex flex-1 gap-2"
            onSubmit={async (e) => {
              e.preventDefault();
              if (await onSavePhone(phone)) setEditingPhone(false);
            }}
          >
            <input
              inputMode="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder={kl.addPhone}
              className="indic-script h-10 min-w-0 flex-1 rounded-lg border border-earth-200 px-2 text-sm focus:border-brand-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!phone.trim() || busy === "phone"}
              className="indic-script h-10 rounded-lg bg-earth-900 px-3 text-sm font-semibold text-white disabled:opacity-40"
            >
              {kl.save}
            </button>
          </form>
        ) : (
          <button
            type="button"
            onClick={() => setEditingPhone(true)}
            className="text-earth-700 hover:underline"
          >
            {customer.phone}
          </button>
        )}
      </div>

      {speakBlock}
      {resultCard}
      {error && (
        <p className="indic-script rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">
          {error}
        </p>
      )}

      <div>
        <p className="indic-script mb-2 text-sm font-semibold text-earth-500">
          {kl.history}
        </p>
        <ul className="space-y-2">
          {entries.map((e) => (
            <li
              key={e.entry_id}
              className="flex items-start gap-3 rounded-xl border border-earth-100 bg-white p-3"
            >
              <span
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${e.kind === "payment" ? "bg-leaf-50 text-leaf-700" : "bg-sindoor-50 text-sindoor-600"}`}
              >
                {e.kind === "payment" ? (
                  <ArrowDownLeft className="h-4 w-4" />
                ) : (
                  <ArrowUpRight className="h-4 w-4" />
                )}
              </span>
              <span className="min-w-0 flex-1">
                <span className="indic-script flex flex-wrap items-baseline gap-x-2">
                  <b
                    className={
                      e.kind === "payment"
                        ? "text-leaf-700"
                        : "text-sindoor-600"
                    }
                  >
                    {e.kind === "payment" ? "−" : "+"}
                    {rupees(e.amount_paise)}
                  </b>
                  <span className="text-sm text-earth-600">
                    {e.kind === "payment" ? kl.payment : kl.credit}
                  </span>
                  {e.edited && e.original_amount_paise !== null && (
                    <span className="text-xs text-earth-400 line-through">
                      {rupees(e.original_amount_paise)}
                    </span>
                  )}
                </span>
                {e.items.length > 0 ? (
                  <ul className="indic-script mt-0.5 space-y-0.5 text-sm text-earth-700">
                    {e.items.map((item, i) => (
                      <li key={i}>• {itemLine(item)}</li>
                    ))}
                  </ul>
                ) : (
                  e.description && (
                    <span className="indic-script block text-sm text-earth-700">
                      {e.description}
                    </span>
                  )
                )}
                {e.quote && (
                  <span className="indic-script mt-0.5 block text-xs text-earth-400">
                    {kl.youSaid}: &ldquo;{e.quote}&rdquo;
                  </span>
                )}
                <span className="mt-0.5 flex items-center gap-1 text-xs font-medium text-earth-500">
                  <Clock className="h-3 w-3" />
                  {whenText(e.occurred_at, locale)}
                </span>
              </span>
              <button
                type="button"
                aria-label={kl.deleteEntry}
                title={kl.deleteEntry}
                disabled={busy === `del-${e.entry_id}`}
                onClick={() => onDeleteEntry(e.entry_id)}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600"
              >
                {busy === `del-${e.entry_id}` ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Trash2 className="h-4 w-4" />
                )}
              </button>
            </li>
          ))}
        </ul>
      </div>

      <button
        type="button"
        onClick={onDeleteCustomer}
        className="indic-script mx-auto flex items-center gap-1.5 text-sm text-sindoor-600 hover:underline"
      >
        <Trash2 className="h-4 w-4" />
        {kl.deleteCustomer}
      </button>
    </div>
  );
}

function ItemLines({
  items,
  when,
  locale,
}: {
  items: KhataItem[];
  when?: string;
  locale: string;
}) {
  const backdated =
    when && Date.now() - new Date(when).getTime() > 10 * 60 * 1000;
  return (
    <span className="w-full pl-1 text-sm text-earth-600">
      {items.map((item, i) => (
        <span key={i} className="block">
          • {itemLine(item)}
        </span>
      ))}
      {backdated && (
        <span className="mt-0.5 flex items-center gap-1 text-xs font-medium text-earth-500">
          <Clock className="h-3 w-3" />
          {new Date(when).toLocaleString(locale, {
            day: "numeric",
            month: "short",
            hour: "numeric",
            minute: "2-digit",
          })}
        </span>
      )}
    </span>
  );
}

function DayLogView({
  log,
  kl,
  locale,
  onPickDate,
  onOpenCustomer,
}: {
  log: KhataDayLog | null;
  kl: KhataLabels;
  locale: string;
  onPickDate: (date: string | null) => void;
  onOpenCustomer: (customerId: string) => void;
}) {
  if (!log) {
    return (
      <div className="flex justify-center py-6">
        <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
      </div>
    );
  }
  const dayLabel = (iso: string, index: number) =>
    index === 0
      ? kl.today
      : index === 1
        ? kl.yesterday
        : new Date(`${iso}T00:00:00`).toLocaleDateString(locale, {
            day: "numeric",
            month: "short",
          });
  return (
    <div className="space-y-3">
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
        {log.days.map((d, i) => (
          <button
            key={d.date}
            type="button"
            onClick={() => onPickDate(i === 0 ? null : d.date)}
            className={`indic-script flex shrink-0 flex-col items-center rounded-xl border px-3 py-1.5 text-xs ${d.date === log.date ? "border-brand-600 bg-brand-600 text-white" : "border-earth-200 bg-white text-earth-700"} ${d.count === 0 && d.date !== log.date ? "opacity-50" : ""}`}
          >
            <span className="font-semibold">{dayLabel(d.date, i)}</span>
            <span>{d.count}</span>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="rounded-xl bg-sindoor-50 p-2">
          <p className="indic-script text-[11px] text-sindoor-700">{kl.credit}</p>
          <p className="font-bold text-sindoor-700">
            {rupees(log.totals.credit_paise)}
          </p>
        </div>
        <div className="rounded-xl bg-leaf-50 p-2">
          <p className="indic-script text-[11px] text-leaf-700">
            {kl.payment}
          </p>
          <p className="font-bold text-leaf-700">
            {rupees(log.totals.payment_paise)}
          </p>
        </div>
        <div className="flex items-center justify-center rounded-xl bg-earth-50 p-2">
          <p className="indic-script text-[11px] text-earth-600">
            {kl.entriesCount
              .replace("{n}", String(log.totals.entry_count))
              .replace("{c}", String(log.totals.customer_count))}
          </p>
        </div>
      </div>

      {log.item_totals.length > 0 && (
        <div>
          <p className="indic-script mb-1.5 text-xs font-semibold text-earth-500">
            {kl.itemsTaken}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {log.item_totals.map((t) => (
              <span
                key={`${t.name}-${t.unit}`}
                className="indic-script rounded-full bg-earth-100 px-2.5 py-1 text-[13px] text-earth-800"
              >
                {t.name}
                {t.quantity ? ` ${t.quantity}` : ""}
                {t.unit ? ` ${t.unit}` : ""}
                {t.times > 1 ? ` · ×${t.times}` : ""}
              </span>
            ))}
          </div>
        </div>
      )}

      {log.entries.length === 0 ? (
        <p className="indic-script rounded-2xl border border-dashed border-earth-300 p-5 text-center text-sm text-earth-500">
          {kl.noEntriesDay}
        </p>
      ) : (
        <ol className="space-y-2" aria-label={kl.logTab}>
          {log.entries.map((e) => (
            <li key={e.entry_id}>
              <button
                type="button"
                onClick={() => onOpenCustomer(e.customer_id)}
                className="flex w-full items-start gap-3 rounded-xl border border-earth-100 bg-white p-3 text-left hover:border-brand-200"
              >
                <span className="w-14 shrink-0 pt-0.5 text-sm font-bold text-earth-900">
                  {new Date(e.occurred_at).toLocaleTimeString(locale, {
                    hour: "numeric",
                    minute: "2-digit",
                  })}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="indic-script flex flex-wrap items-baseline gap-x-2">
                    <b className="text-earth-900">{e.customer_name}</b>
                    <b
                      className={
                        e.kind === "payment"
                          ? "text-leaf-700"
                          : "text-sindoor-600"
                      }
                    >
                      {e.kind === "payment" ? "−" : "+"}
                      {rupees(e.amount_paise)}
                    </b>
                    <span className="text-xs text-earth-500">
                      {e.kind === "payment" ? kl.payment : kl.credit}
                    </span>
                  </span>
                  {e.items.length > 0 ? (
                    <span className="indic-script block text-sm text-earth-600">
                      {e.items.map((i) => itemLine(i)).join(", ")}
                    </span>
                  ) : (
                    e.description && (
                      <span className="indic-script block text-sm text-earth-600">
                        {e.description}
                      </span>
                    )
                  )}
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
