import { useMemo, useRef, useState } from "react";
import {
  Check,
  Copy,
  FileText,
  Image as ImageIcon,
  Loader2,
  MessageCircle,
} from "lucide-react";
import type { KhataLabels } from "../../data/khataLabels";
import { itemLine, rupees } from "../../data/khataLabels";
import type { KhataCustomerDetail, KhataEntry } from "../../types/khata";
import {
  renderListPdf,
  renderListPng,
  safeFileName,
  shareOrDownloadFile,
} from "../../utils/listExport";

type Period = "all" | "month" | "week";

interface StatementRow {
  entry: KhataEntry;
  balanceAfter: number;
}

/** Entries in time order with the running balance, limited to the chosen period. */
function buildStatement(entries: KhataEntry[], period: Period) {
  // Entries arrive newest first. Several said in one sentence share the same time, so for
  // ties keep the order they were said (reverse of arrival) to keep the running balance right.
  const ordered = entries
    .map((entry, index) => ({ entry, index }))
    .sort(
      (a, b) =>
        new Date(a.entry.occurred_at).getTime() -
          new Date(b.entry.occurred_at).getTime() || b.index - a.index,
    )
    .map(({ entry }) => entry);
  const now = new Date();
  const start =
    period === "month"
      ? new Date(now.getFullYear(), now.getMonth(), 1)
      : period === "week"
        ? new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6)
        : null;
  let balance = 0;
  let opening = 0;
  const rows: StatementRow[] = [];
  for (const entry of ordered) {
    balance +=
      entry.kind === "credit" ? entry.amount_paise : -entry.amount_paise;
    if (start && new Date(entry.occurred_at) < start) {
      opening = balance;
      continue;
    }
    rows.push({ entry, balanceAfter: balance });
  }
  const inPeriod = rows.map((r) => r.entry);
  return {
    rows,
    opening: start ? opening : 0,
    closing: balance,
    credit: inPeriod
      .filter((e) => e.kind === "credit")
      .reduce((n, e) => n + e.amount_paise, 0),
    paid: inPeriod
      .filter((e) => e.kind === "payment")
      .reduce((n, e) => n + e.amount_paise, 0),
    start,
  };
}

function when(iso: string, locale: string) {
  return new Date(iso).toLocaleString(locale, {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function CustomerStatement({
  detail,
  shopName,
  kl,
  locale,
  variant = "owner",
}: {
  detail: KhataCustomerDetail;
  shopName: string;
  kl: KhataLabels;
  locale: string;
  /** "public": the customer's own view (save as image/PDF only). */
  variant?: "owner" | "public";
}) {
  const [period, setPeriod] = useState<Period>("all");
  const [busy, setBusy] = useState<"image" | "pdf" | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const cardRef = useRef<HTMLDivElement | null>(null);
  const { customer } = detail;
  const st = useMemo(
    () => buildStatement(detail.entries, period),
    [detail.entries, period],
  );
  const today = new Date().toLocaleDateString(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const statusLabel =
    st.closing > 0 ? kl.totalDue : st.closing < 0 ? kl.advance : kl.settled;

  const text = useMemo(() => {
    const lines = [
      `*${shopName} — ${kl.statement}*`,
      `${customer.name}${customer.phone ? ` · ${customer.phone}` : ""}`,
      today,
      "",
    ];
    if (st.start) lines.push(`${kl.openingBalance}: ${rupees(st.opening)}`);
    for (const { entry, balanceAfter } of st.rows) {
      const kind = entry.kind === "credit" ? kl.credit : kl.payment;
      const items = entry.items.length
        ? ` (${entry.items.map((i) => itemLine(i)).join(", ")})`
        : entry.description
          ? ` (${entry.description})`
          : "";
      lines.push(
        `${when(entry.occurred_at, locale)} — ${kind} ${rupees(entry.amount_paise)}${items} → ${rupees(balanceAfter)}`,
      );
    }
    lines.push("", `*${statusLabel}: ${rupees(Math.abs(st.closing))}*`);
    return lines.join("\n");
  }, [st, shopName, customer, today, locale, kl, statusLabel]);

  const baseName = safeFileName(`${customer.name}-${kl.statement}`);

  const exportFile = async (kind: "image" | "pdf") => {
    if (!cardRef.current) return;
    setBusy(kind);
    setError("");
    try {
      const blob =
        kind === "image"
          ? await renderListPng(cardRef.current)
          : await renderListPdf(cardRef.current);
      await shareOrDownloadFile(
        blob,
        `${baseName}.${kind === "image" ? "png" : "pdf"}`,
        `${customer.name} — ${kl.statement}`,
      );
    } catch {
      setError(kl.failed);
    } finally {
      setBusy(null);
    }
  };

  const shareText = async () => {
    const nav = navigator as Navigator & {
      share?: (data: ShareData) => Promise<void>;
    };
    if (nav.share) {
      try {
        await nav.share({ text, title: customer.name });
        return;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
      }
    }
    const to = customer.phone ? `91${customer.phone}` : "";
    window.open(
      `https://wa.me/${to}?text=${encodeURIComponent(text)}`,
      "_blank",
      "noopener",
    );
  };

  return (
    <div className="space-y-4">
      <div
        className="grid grid-cols-3 rounded-xl bg-earth-100 p-1"
        role="tablist"
      >
        {(["all", "month", "week"] as const).map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={period === key}
            onClick={() => setPeriod(key)}
            className={`indic-script h-10 rounded-lg text-sm font-semibold ${period === key ? "bg-white text-earth-900 shadow-sm" : "text-earth-500"}`}
          >
            {key === "all"
              ? kl.periodAll
              : key === "month"
                ? kl.periodMonth
                : kl.periodWeek}
          </button>
        ))}
      </div>

      {/* This card is both the preview and what the image / PDF captures. */}
      <div className="overflow-hidden rounded-2xl border border-earth-200 bg-earth-50 p-3">
        <div
          ref={cardRef}
          className="mx-auto w-full max-w-[420px] bg-white px-5 py-5 text-earth-900"
        >
          <p className="indic-script text-lg font-bold leading-tight">
            {shopName}
          </p>
          <p className="indic-script text-xs text-earth-500">
            {kl.statement} · {today}
          </p>
          <div className="mt-3 flex items-end justify-between gap-3 border-b border-earth-200 pb-3">
            <div className="min-w-0">
              <p className="indic-script truncate text-base font-bold">
                {customer.name}
              </p>
              {customer.phone && (
                <p className="text-xs text-earth-500">{customer.phone}</p>
              )}
            </div>
            <div className="text-right">
              <p className="indic-script text-[11px] text-earth-500">
                {statusLabel}
              </p>
              <p
                className={`text-xl font-bold ${st.closing > 0 ? "text-sindoor-600" : st.closing < 0 ? "text-leaf-700" : "text-earth-500"}`}
              >
                {rupees(Math.abs(st.closing))}
              </p>
            </div>
          </div>

          {st.start && (
            <p className="indic-script mt-2 flex justify-between text-xs text-earth-500">
              <span>{kl.openingBalance}</span>
              <span className="font-semibold">{rupees(st.opening)}</span>
            </p>
          )}

          {st.rows.length === 0 ? (
            <p className="indic-script py-4 text-center text-sm text-earth-500">
              {kl.noEntriesDay}
            </p>
          ) : (
            <table className="mt-2 w-full text-left text-[13px]">
              <thead>
                <tr className="indic-script text-[11px] text-earth-400">
                  <th className="py-1 font-medium">{kl.dateTime}</th>
                  <th className="py-1 font-medium">{kl.details}</th>
                  <th className="py-1 text-right font-medium">₹</th>
                  <th className="py-1 text-right font-medium">
                    {kl.balanceNow}
                  </th>
                </tr>
              </thead>
              <tbody>
                {st.rows.map(({ entry, balanceAfter }) => (
                  <tr
                    key={entry.entry_id}
                    className="border-t border-earth-100 align-top"
                  >
                    <td className="whitespace-nowrap py-1.5 pr-2 text-earth-500">
                      {when(entry.occurred_at, locale)}
                    </td>
                    <td className="indic-script py-1.5 pr-2">
                      <span
                        className={
                          entry.kind === "payment"
                            ? "font-semibold text-leaf-700"
                            : "font-semibold"
                        }
                      >
                        {entry.kind === "payment" ? kl.payment : kl.credit}
                      </span>
                      {entry.items.length > 0
                        ? entry.items.map((item, i) => (
                            <span key={i} className="block text-earth-600">
                              {itemLine(item)}
                            </span>
                          ))
                        : entry.description && (
                            <span className="block text-earth-600">
                              {entry.description}
                            </span>
                          )}
                    </td>
                    <td
                      className={`whitespace-nowrap py-1.5 text-right font-semibold ${entry.kind === "payment" ? "text-leaf-700" : "text-sindoor-600"}`}
                    >
                      {entry.kind === "payment" ? "−" : "+"}
                      {rupees(entry.amount_paise)}
                    </td>
                    <td className="whitespace-nowrap py-1.5 pl-2 text-right">
                      {rupees(balanceAfter)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <div className="indic-script mt-3 space-y-0.5 border-t border-earth-200 pt-2 text-sm">
            <p className="flex justify-between">
              <span className="text-earth-500">{kl.credit}</span>
              <span>{rupees(st.credit)}</span>
            </p>
            <p className="flex justify-between">
              <span className="text-earth-500">{kl.payment}</span>
              <span>{rupees(st.paid)}</span>
            </p>
            <p className="flex justify-between text-base font-bold">
              <span>{statusLabel}</span>
              <span
                className={
                  st.closing > 0 ? "text-sindoor-600" : "text-leaf-700"
                }
              >
                {rupees(Math.abs(st.closing))}
              </span>
            </p>
          </div>
          <p className="mt-4 text-right text-[10px] text-earth-400">Vakyam</p>
        </div>
      </div>

      {error && (
        <p className="indic-script rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">
          {error}
        </p>
      )}

      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => void exportFile("image")}
          className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl border border-earth-200 bg-white text-sm font-semibold text-earth-700 hover:border-brand-300 disabled:opacity-60"
        >
          {busy === "image" ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <ImageIcon className="h-5 w-5" />
          )}
          {kl.shareImage}
        </button>
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => void exportFile("pdf")}
          className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl border border-earth-200 bg-white text-sm font-semibold text-earth-700 hover:border-brand-300 disabled:opacity-60"
        >
          {busy === "pdf" ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <FileText className="h-5 w-5" />
          )}
          {kl.sharePdf}
        </button>
        {variant === "owner" && (
          <>
            <button
              type="button"
              onClick={() => void shareText()}
              className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl bg-[#25D366] text-sm font-bold text-white"
            >
              <MessageCircle className="h-5 w-5" />
              {kl.shareWhatsapp}
            </button>
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(text);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                } catch {
                  setError(kl.failed);
                }
              }}
              className="indic-script flex h-14 items-center justify-center gap-2 rounded-2xl border border-earth-200 bg-white text-sm font-semibold text-earth-700"
            >
              {copied ? (
                <Check className="h-5 w-5" />
              ) : (
                <Copy className="h-5 w-5" />
              )}
              {copied ? kl.copied : kl.copy}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
