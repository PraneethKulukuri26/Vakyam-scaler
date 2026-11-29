import { useRef, useState, type ReactNode } from "react";
import { Check, Copy, FileText, Image as ImageIcon, Loader2, MessageCircle } from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import type { WorkspaceListArtifact } from "../../types/workspace";
import {
  formatListText,
  renderListPdf,
  renderListPng,
  safeFileName,
  shareOrDownloadFile,
} from "../../utils/listExport";
import { Sheet } from "./Sheet";

interface ShareListSheetProps {
  list: WorkspaceListArtifact | null;
  labels: LocalizedLabels;
  onClose: () => void;
}

type Busy = "image" | "pdf" | null;

export function ShareListSheet({ list, labels, onClose }: ShareListSheetProps) {
  const { t, locale } = labels;
  const cardRef = useRef<HTMLDivElement | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  if (!list) return null;
  const text = formatListText(list, locale);
  const baseName = safeFileName(list.title);

  const exportFile = async (kind: "image" | "pdf") => {
    if (!cardRef.current) return;
    setBusy(kind);
    setError("");
    try {
      const blob =
        kind === "image"
          ? await renderListPng(cardRef.current)
          : await renderListPdf(cardRef.current);
      await shareOrDownloadFile(blob, `${baseName}.${kind === "image" ? "png" : "pdf"}`, list.title);
    } catch {
      setError(t.failed);
    } finally {
      setBusy(null);
    }
  };

  const shareText = async () => {
    setError("");
    const nav = navigator as Navigator & { share?: (data: ShareData) => Promise<void> };
    if (nav.share) {
      try {
        await nav.share({ text, title: list.title });
        return;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
      }
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener");
  };

  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError(t.failed);
    }
  };

  const date = new Date().toLocaleDateString(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  let counter = 0;

  return (
    <Sheet open title={t.share} subtitle={list.title} onClose={onClose}>
      {/* This card is both the on-screen preview and what the image/PDF captures. */}
      <div className="overflow-hidden rounded-2xl border border-earth-200 bg-earth-50 p-3">
        <div ref={cardRef} className="mx-auto w-full max-w-[400px] bg-white px-6 py-5 text-earth-900">
          <p className="indic-script text-xl font-bold leading-tight">{list.title}</p>
          <p className="mt-0.5 text-xs text-earth-500">{date}</p>
          {list.categories
            .filter((category) => category.items.length > 0)
            .map((category) => (
              <div key={category.category_id} className="mt-4">
                <p className="indic-script border-b border-earth-200 pb-1 text-sm font-semibold text-brand-700">
                  {category.name}
                </p>
                <ol className="mt-1.5 space-y-1">
                  {category.items.map((item) => {
                    counter += 1;
                    const amount = [item.quantity, item.unit].filter(Boolean).join(" ");
                    return (
                      <li key={item.item_id} className="indic-script flex items-baseline gap-2 text-base">
                        <span className="w-6 shrink-0 text-right text-sm text-earth-400">
                          {counter}.
                        </span>
                        <span className={`flex-1 ${item.checked ? "text-earth-400 line-through" : ""}`}>
                          {item.name}
                        </span>
                        {amount && <span className="shrink-0 font-semibold">{amount}</span>}
                      </li>
                    );
                  })}
                </ol>
              </div>
            ))}
          <p className="mt-5 text-right text-[10px] text-earth-400">Vakyam</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <ShareButton
          icon={busy === "image" ? <Loader2 className="h-6 w-6 animate-spin" /> : <ImageIcon className="h-6 w-6" />}
          label={busy === "image" ? t.preparing : t.shareImage}
          disabled={busy !== null}
          onClick={() => void exportFile("image")}
        />
        <ShareButton
          icon={busy === "pdf" ? <Loader2 className="h-6 w-6 animate-spin" /> : <FileText className="h-6 w-6" />}
          label={busy === "pdf" ? t.preparing : t.sharePdf}
          disabled={busy !== null}
          onClick={() => void exportFile("pdf")}
        />
        <ShareButton
          icon={<MessageCircle className="h-6 w-6" />}
          label={t.shareText}
          onClick={() => void shareText()}
        />
        <ShareButton
          icon={copied ? <Check className="h-6 w-6" /> : <Copy className="h-6 w-6" />}
          label={copied ? t.copied : t.copyText}
          onClick={() => void copyText()}
        />
      </div>
      {error && <p className="indic-script mt-3 text-sm text-sindoor-700">{error}</p>}
    </Sheet>
  );
}

function ShareButton({
  icon,
  label,
  disabled = false,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="flex h-20 flex-col items-center justify-center gap-1.5 rounded-2xl border border-earth-200 bg-white text-earth-700 hover:border-brand-300 hover:text-brand-600 disabled:opacity-60"
    >
      {icon}
      <span className="indic-script text-sm font-semibold">{label}</span>
    </button>
  );
}
