import { useState, type FormEvent } from "react";
import { Check, Download, History, Loader2, Mic, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Badge } from "../ui/Badge";
import type { WorkspaceListArtifact, WorkspaceListRevisionItem } from "../../types/workspace";

interface WorkspaceListCardProps {
  list: WorkspaceListArtifact;
  isVoiceTarget?: boolean;
  onSelectVoiceTarget: (list: WorkspaceListArtifact) => void;
  onAddItem: (
    list: WorkspaceListArtifact,
    payload: { name: string; categoryName: string; quantity: string; unit: string },
  ) => Promise<void>;
  onToggleItem: (list: WorkspaceListArtifact, itemId: string, checked: boolean) => Promise<void>;
  onDeleteItem: (list: WorkspaceListArtifact, itemId: string) => Promise<void>;
  onExportList: (listId: string, format: "md" | "csv" | "json") => Promise<void>;
  onDeleteList: (listId: string) => Promise<unknown>;
  onLoadRevisions: (listId: string) => Promise<WorkspaceListRevisionItem[]>;
  onRestoreRevision: (
    list: WorkspaceListArtifact,
    revisionId: string,
  ) => Promise<void>;
  /** Plain layout for the list sheet: no duplicate title, voice button, or file-format jargon. */
  compact?: boolean;
}

export function WorkspaceListCard({
  list,
  isVoiceTarget = false,
  compact = false,
  onSelectVoiceTarget,
  onAddItem,
  onToggleItem,
  onDeleteItem,
  onExportList,
  onDeleteList,
  onLoadRevisions,
  onRestoreRevision,
}: WorkspaceListCardProps) {
  const [itemName, setItemName] = useState("");
  const [categoryName, setCategoryName] = useState("General");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [restoringRevId, setRestoringRevId] = useState<string | null>(null);
  const [revisions, setRevisions] = useState<WorkspaceListRevisionItem[]>([]);

  const totalItems = list.categories.reduce((acc, cat) => acc + cat.items.length, 0);

  const handleToggleHistory = async () => {
    if (historyOpen) {
      setHistoryOpen(false);
      return;
    }
    setHistoryOpen(true);
    setHistoryLoading(true);
    setErrorMsg("");
    try {
      const items = await onLoadRevisions(list.list_id);
      setRevisions(items);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not load revision history.");
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleRestore = async (revisionId: string) => {
    setRestoringRevId(revisionId);
    setErrorMsg("");
    try {
      await onRestoreRevision(list, revisionId);
      const updated = await onLoadRevisions(list.list_id);
      setRevisions(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not restore revision.");
    } finally {
      setRestoringRevId(null);
    }
  };

  const handleAddSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = itemName.trim();
    if (!cleaned) return;
    setErrorMsg("");
    setIsBusy(true);
    try {
      await onAddItem(list, {
        name: cleaned,
        categoryName: categoryName.trim() || "General",
        quantity: quantity.trim(),
        unit: unit.trim(),
      });
      setItemName("");
      setQuantity("");
      setUnit("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not add item.");
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <article
      className={
        compact
          ? "bg-white"
          : `rounded-2xl border bg-white p-5  transition-colors sm:p-6 ${
              isVoiceTarget ? "border-brand-600 ring-2 ring-brand-100" : "border-earth-200"
            }`
      }
    >
      <div className="flex flex-col justify-between gap-3 border-b border-earth-100 pb-4 sm:flex-row sm:items-start">
        <div>
          {compact ? (
            <p className="text-sm text-earth-500">
              {totalItems} {totalItems === 1 ? "item" : "items"}
            </p>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-lg font-bold text-earth-900">{list.title}</h4>
              <Badge tone="neutral">v{list.revision}</Badge>
              <Badge tone="indigo">
                {totalItems} {totalItems === 1 ? "item" : "items"}
              </Badge>
              {isVoiceTarget && <Badge tone="indigo">Voice Target</Badge>}
            </div>
          )}
          {list.description && (
            <p className="mt-1 text-xs text-earth-500">{list.description}</p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!compact && (
            <button
              type="button"
              onClick={() => onSelectVoiceTarget(list)}
              className="inline-flex items-center gap-1 rounded-lg border border-brand-200 bg-brand-50 px-2.5 py-1.5 text-xs font-semibold text-brand-600 hover:bg-brand-100"
            >
              <Mic className="h-3.5 w-3.5" />
              Update by Voice
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleToggleHistory()}
            className="inline-flex items-center gap-1 rounded-lg border border-earth-200 bg-earth-50 px-2.5 py-1.5 text-xs font-medium text-earth-900 hover:border-brand-200 hover:text-brand-600"
          >
            <History className="h-3.5 w-3.5" />
            {historyOpen ? "Hide History" : "History"}
          </button>
          {compact ? (
            <button
              type="button"
              onClick={() => onExportList(list.list_id, "csv")}
              className="inline-flex items-center gap-1 rounded-lg border border-earth-200 bg-earth-50 px-2.5 py-1.5 text-xs font-medium text-earth-900 hover:border-brand-200 hover:text-brand-600"
            >
              <Download className="h-3.5 w-3.5" />
              Download
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={() => onExportList(list.list_id, "md")}
                className="inline-flex items-center gap-1 rounded-lg border border-earth-200 bg-earth-50 px-2.5 py-1.5 text-xs font-medium text-earth-900 hover:border-brand-200 hover:text-brand-600"
              >
                <Download className="h-3.5 w-3.5" />
                MD
              </button>
              <button
                type="button"
                onClick={() => onExportList(list.list_id, "csv")}
                className="inline-flex items-center gap-1 rounded-lg border border-earth-200 bg-earth-50 px-2.5 py-1.5 text-xs font-medium text-earth-900 hover:border-brand-200 hover:text-brand-600"
              >
                CSV
              </button>
            </>
          )}
          {confirmDelete ? (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => onDeleteList(list.list_id)}
                className="rounded-lg bg-sindoor-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-sindoor-700"
              >
                Confirm Delete
              </button>
              <button
                type="button"
                onClick={() => setConfirmDelete(false)}
                className="rounded-lg border border-earth-200 px-2 py-1.5 text-xs text-earth-500 hover:bg-earth-50"
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              aria-label={`Delete list ${list.title}`}
              className="rounded-lg border border-earth-200 p-1.5 text-earth-500 hover:border-sindoor-200 hover:bg-sindoor-50 hover:text-sindoor-600"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {historyOpen && (
        <div className="mt-4 rounded-xl border border-earth-200 bg-earth-50 p-3.5">
          <div className="flex items-center justify-between text-xs font-semibold text-earth-900">
            <span>Revision Timeline</span>
            <button
              type="button"
              onClick={async () => {
                setHistoryLoading(true);
                try {
                  setRevisions(await onLoadRevisions(list.list_id));
                } finally {
                  setHistoryLoading(false);
                }
              }}
              className="text-[11px] font-medium text-brand-600 hover:underline"
            >
              Refresh
            </button>
          </div>
          {historyLoading ? (
            <div className="mt-2 flex items-center gap-2 text-xs text-earth-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-600" />
              <span>Loading revisions...</span>
            </div>
          ) : revisions.length === 0 ? (
            <p className="mt-2 text-xs text-earth-500">No revision records recorded yet.</p>
          ) : (
            <ul className="mt-2.5 space-y-2">
              {revisions.map((rev) => {
                const isCurrent = rev.revision_number === list.revision;
                return (
                  <li
                    key={rev.revision_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-earth-200/80 bg-white px-3 py-2 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold text-earth-900">v{rev.revision_number}</span>
                        <Badge tone={rev.actor_type === "voice" || rev.actor_type === "ai" ? "indigo" : "neutral"}>
                          {rev.actor_type}
                        </Badge>
                        {isCurrent && <Badge tone="neutral">Current</Badge>}
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-earth-600">{rev.summary}</p>
                    </div>
                    {!isCurrent && (
                      <button
                        type="button"
                        disabled={restoringRevId === rev.revision_id}
                        onClick={() => void handleRestore(rev.revision_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-earth-200 bg-earth-50 px-2.5 py-1 text-[11px] font-semibold text-earth-900 hover:border-brand-300 hover:text-brand-600 disabled:opacity-50"
                      >
                        {restoringRevId === rev.revision_id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <RotateCcw className="h-3 w-3" />
                        )}
                        Restore
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {list.categories.length === 0 ? (
        <p className="mt-4 text-xs text-earth-500">
          No items yet. Add your first item below.
        </p>
      ) : (
        <div className="mt-4 space-y-4">
          {list.categories.map((cat) => (
            <div key={cat.category_id}>
              <h5 className="text-xs font-semibold tracking-wide text-brand-600 uppercase">
                {cat.name}
              </h5>
              <ul className="mt-2 divide-y divide-earth-100 rounded-xl border border-earth-100 bg-earth-50">
                {cat.items.map((item) => (
                  <li
                    key={item.item_id}
                    className="flex items-center justify-between gap-3 px-3.5 py-2.5"
                  >
                    <button
                      type="button"
                      onClick={() => onToggleItem(list, item.item_id, !item.checked)}
                      className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                    >
                      <span
                        className={`flex h-4.5 w-4.5 shrink-0 items-center justify-center rounded border transition-colors ${
 item.checked
                            ? "border-brand-600 bg-brand-600 text-white"
                            : "border-earth-300 bg-white"
                        }`}
                      >
                        {item.checked && <Check className="h-3 w-3" />}
                      </span>
                      <span
                        className={`indic-script truncate text-sm font-medium ${
 item.checked ? "text-earth-400 line-through" : "text-earth-900"
                        }`}
                      >
                        {item.name}
                      </span>
                      {item.original_name && item.original_name !== item.name && (
                        <span className="indic-script truncate text-xs text-earth-500">
                          ({item.original_name})
                        </span>
                      )}
                    </button>

                    <div className="flex shrink-0 items-center gap-2">
                      {(item.quantity || item.unit) && (
                        <span className="rounded-md bg-white px-2 py-0.5 text-xs font-medium text-earth-600 ring-1 ring-earth-200/80">
                          {[item.quantity, item.unit].filter(Boolean).join(" ")}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => onDeleteItem(list, item.item_id)}
                        aria-label={`Delete item ${item.name}`}
                        className="rounded p-1 text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleAddSubmit} className="mt-4 grid grid-cols-12 gap-2 border-t border-earth-100 pt-4">
        <input
          type="text"
          value={itemName}
          onChange={(e) => setItemName(e.target.value)}
          placeholder="Add item to this list..."
          maxLength={160}
          className="indic-script col-span-12 h-9 rounded-lg border border-earth-200 bg-earth-50 px-3 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none sm:col-span-5"
        />
        <input
          type="text"
          value={categoryName}
          onChange={(e) => setCategoryName(e.target.value)}
          placeholder="Category"
          maxLength={80}
          className="col-span-4 h-9 rounded-lg border border-earth-200 bg-earth-50 px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none sm:col-span-3"
        />
        <input
          type="text"
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
          placeholder="Qty"
          maxLength={16}
          className="col-span-3 h-9 rounded-lg border border-earth-200 bg-earth-50 px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none sm:col-span-1"
        />
        <input
          type="text"
          value={unit}
          onChange={(e) => setUnit(e.target.value)}
          placeholder="Unit"
          maxLength={40}
          className="col-span-3 h-9 rounded-lg border border-earth-200 bg-earth-50 px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none sm:col-span-2"
        />
        <button
          type="submit"
          disabled={isBusy || !itemName.trim()}
          aria-label="Add item"
          className="col-span-2 flex h-9 items-center justify-center rounded-lg bg-brand-600 text-xs font-semibold text-white transition-colors hover:bg-brand-700 disabled:opacity-50 sm:col-span-1"
        >
          {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-4 w-4" />}
        </button>
      </form>
      {errorMsg && (
        <p role="alert" className="mt-2 text-xs font-medium text-sindoor-600">
          {errorMsg}
        </p>
      )}
    </article>
  );
}
