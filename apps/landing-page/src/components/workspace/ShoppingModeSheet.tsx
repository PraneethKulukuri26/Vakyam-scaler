import { useState } from "react";
import { Check, CheckCircle2, Circle, Mic } from "lucide-react";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import type { WorkspaceListArtifact, WorkspaceListItemEntry } from "../../types/workspace";
import { Sheet } from "./Sheet";

interface ShoppingModeSheetProps {
  list: WorkspaceListArtifact | null;
  labels: LocalizedLabels;
  onToggle: (list: WorkspaceListArtifact, itemId: string, checked: boolean) => Promise<void>;
  /** Opens voice capture targeting this list ("కందిపప్పు తీసుకున్నా"). */
  onSpeak: (list: WorkspaceListArtifact) => void;
  onClose: () => void;
}

function amountOf(item: WorkspaceListItemEntry): string {
  return [item.quantity, item.unit].filter(Boolean).join(" ");
}

/** Hands-busy checklist: huge rows, remaining items first, tick by tap or by voice. */
export function ShoppingModeSheet({ list, labels, onToggle, onSpeak, onClose }: ShoppingModeSheetProps) {
  const { t, en, isNative } = labels;
  const [pendingIds, setPendingIds] = useState<Set<string>>(new Set());
  const [confirmFinish, setConfirmFinish] = useState(false);

  if (!list) return null;
  const items = list.categories.flatMap((category) =>
    category.items.map((item) => ({ item, category: category.name })),
  );
  const remaining = items.filter(({ item }) => !item.checked);
  const done = items.filter(({ item }) => item.checked);
  const progress = items.length ? Math.round((done.length / items.length) * 100) : 0;

  const toggle = async (item: WorkspaceListItemEntry) => {
    setConfirmFinish(false);
    setPendingIds((prev) => new Set(prev).add(item.item_id));
    try {
      await onToggle(list, item.item_id, !item.checked);
    } finally {
      setPendingIds((prev) => {
        const next = new Set(prev);
        next.delete(item.item_id);
        return next;
      });
    }
  };

  const finish = () => {
    if (remaining.length > 0 && !confirmFinish) {
      setConfirmFinish(true);
      return;
    }
    onClose();
  };

  const row = ({ item, category }: { item: WorkspaceListItemEntry; category: string }) => {
    return (
      <li key={item.item_id}>
        <button
          type="button"
          disabled={pendingIds.size > 0}
          onClick={() => void toggle(item)}
          aria-pressed={item.checked}
          className={`flex min-h-16 w-full items-center gap-4 rounded-2xl border px-4 py-3 text-left transition-colors disabled:opacity-60 ${
 item.checked
              ? "border-leaf-100 bg-leaf-50/60"
              : "border-earth-200 bg-white hover:border-brand-300"
          }`}
        >
          {item.checked ? (
            <CheckCircle2 className="h-8 w-8 shrink-0 text-leaf-600" />
          ) : (
            <Circle className="h-8 w-8 shrink-0 text-earth-300" />
          )}
          <span className="min-w-0 flex-1">
            <span
              className={`indic-script block text-lg font-semibold ${
 item.checked ? "text-earth-400 line-through" : "text-earth-900"
              }`}
            >
              {item.name}
            </span>
            <span className="indic-script block text-xs text-earth-400">{category}</span>
          </span>
          {amountOf(item) && (
            <span
              className={`shrink-0 text-base font-bold ${item.checked ? "text-earth-400" : "text-brand-800"}`}
            >
              {amountOf(item)}
            </span>
          )}
        </button>
      </li>
    );
  };

  return (
    <Sheet open title={t.shopping} subtitle={list.title} onClose={onClose}>
      <div className="mb-4">
        <div className="flex items-baseline justify-between">
          <p className="indic-script text-base font-semibold text-earth-900">
            {done.length} / {items.length} {t.bought}
          </p>
          {remaining.length > 0 && (
            <p className="indic-script text-sm text-earth-500">
              {remaining.length} {t.itemsLeft}
            </p>
          )}
        </div>
        <div className="mt-2 h-3 overflow-hidden rounded-full bg-earth-100">
          <div
            className="h-full rounded-full bg-leaf-500 transition-all"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {remaining.length === 0 && items.length > 0 && (
        <p className="indic-script mb-4 flex items-center gap-2 rounded-2xl bg-leaf-50 px-4 py-3 text-base font-semibold text-leaf-800">
          <Check className="h-5 w-5" />
          {t.allBought}
        </p>
      )}

      <ul className="space-y-2">{remaining.map(row)}</ul>
      {done.length > 0 && <ul className="mt-4 space-y-2">{done.map(row)}</ul>}

      <div className="sticky bottom-0 -mx-4 mt-5 space-y-2 bg-white px-4 pb-1 pt-3 sm:-mx-6 sm:px-6">
        {confirmFinish && (
          <div className="flex items-center justify-between gap-2 rounded-xl bg-haldi-50 px-3 py-2">
            <p className="indic-script text-sm font-medium text-haldi-900">
              {remaining.length} {t.itemsLeft}
            </p>
            <button
              type="button"
              onClick={() => setConfirmFinish(false)}
              className="indic-script h-9 shrink-0 rounded-lg bg-white px-3 text-sm font-semibold text-haldi-900"
            >
              {t.keepShopping}
            </button>
          </div>
        )}
        <div className="flex gap-3">
          <button
            type="button"
            onClick={() => onSpeak(list)}
            className="flex h-14 flex-1 items-center justify-center gap-2 rounded-full bg-brand-600 text-white hover:bg-brand-700"
          >
            <Mic className="h-6 w-6" />
            <span className="flex flex-col items-start leading-tight">
              <span className="indic-script text-base font-bold">{t.speakToTick}</span>
              {isNative && <span className="text-[11px] text-brand-100">{en.speakToTick}</span>}
            </span>
          </button>
          <button
            type="button"
            onClick={finish}
            className="indic-script h-14 shrink-0 rounded-full border border-earth-200 bg-white px-5 text-base font-semibold text-earth-700 hover:border-leaf-300 hover:text-leaf-700"
          >
            {t.finish}
          </button>
        </div>
      </div>
    </Sheet>
  );
}
