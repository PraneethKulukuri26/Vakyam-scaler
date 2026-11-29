import { useState, type FormEvent } from "react";
import { ListPlus, Loader2, Plus, Trash2 } from "lucide-react";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import type {
  InitialListItemInput,
  UseCaseDescriptorItem,
} from "../../types/workspace";

interface DraftItemRow {
  key: string;
  name: string;
  categoryName: string;
  quantity: string;
  unit: string;
}

interface CreateListPanelProps {
  useCase: UseCaseDescriptorItem;
  workspaceName: string;
  onCreateList: (payload: {
    title: string;
    description: string | null;
    items: InitialListItemInput[];
  }) => Promise<void>;
  /** Hide the card chrome and header when shown inside a sheet that already has a title. */
  compact?: boolean;
}

function emptyDraftRow(index: number): DraftItemRow {
  return {
    key: `draft_${Date.now()}_${index}`,
    name: "",
    categoryName: "General",
    quantity: "",
    unit: "",
  };
}

export function CreateListPanel({
  useCase,
  workspaceName,
  onCreateList,
  compact = false,
}: CreateListPanelProps) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [draftItems, setDraftItems] = useState<DraftItemRow[]>([
    emptyDraftRow(0),
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const handleRowChange = (
    key: string,
    field: keyof Omit<DraftItemRow, "key">,
    value: string,
  ) => {
    setDraftItems((prev) =>
      prev.map((row) => (row.key === key ? { ...row, [field]: value } : row)),
    );
  };

  const handleAddRow = () => {
    setDraftItems((prev) => [...prev, emptyDraftRow(prev.length)]);
  };

  const handleRemoveRow = (key: string) => {
    setDraftItems((prev) =>
      prev.length > 1 ? prev.filter((r) => r.key !== key) : prev,
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg("");

    const cleanedTitle = title.trim();
    if (!cleanedTitle) {
      setErrorMsg("Please enter a list title (for example, Weekly Groceries).");
      return;
    }

    const itemsPayload: InitialListItemInput[] = [];
    for (const row of draftItems) {
      const cleanedName = row.name.trim();
      if (!cleanedName) continue;
      itemsPayload.push({
        name: cleanedName,
        original_name: cleanedName,
        category_name: row.categoryName.trim() || "General",
        quantity: row.quantity.trim() || null,
        unit: row.unit.trim() || null,
      });
    }

    setSubmitting(true);
    try {
      await onCreateList({
        title: cleanedTitle,
        description: description.trim() || null,
        items: itemsPayload,
      });
      setTitle("");
      setDescription("");
      setDraftItems([emptyDraftRow(0)]);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not create list right now.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className={
        compact
          ? ""
          : "rounded-2xl border border-earth-200 bg-white p-6  sm:p-7"
      }
    >
      {!compact && (
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-earth-100 pb-4">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
              <ListPlus className="h-5 w-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-lg font-bold text-earth-900">
                  {useCase.name}
                </h3>
                <Badge tone="indigo">{workspaceName}</Badge>
              </div>
              <p className="mt-1 text-xs text-earth-500">
                Create a structured list inside this workspace with categories,
                quantities, and regional-language item names.
              </p>
            </div>
          </div>

          <Badge tone={useCase.intelligence_ready ? "indigo" : "neutral"}>
            {useCase.intelligence_ready
              ? "Voice AI Connected"
              : "Structured Builder"}
          </Badge>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className={compact ? "space-y-4" : "mt-5 space-y-4"}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="create-list-title"
              className="block text-xs font-semibold text-earth-900"
            >
              List name <span className="text-sindoor-600">*</span>
            </label>
            <input
              id="create-list-title"
              type="text"
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                if (errorMsg) setErrorMsg("");
              }}
              placeholder="Shop groceries"
              maxLength={120}
              className="mt-1.5 h-10 w-full rounded-xl border border-earth-200 bg-earth-50 px-3.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
            />
          </div>

          <div>
            <label
              htmlFor="create-list-description"
              className="block text-xs font-semibold text-earth-900"
            >
              Note{" "}
              <span className="font-normal text-earth-500">(optional)</span>
            </label>
            <input
              id="create-list-description"
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Short note about this list"
              maxLength={500}
              className="mt-1.5 h-10 w-full rounded-xl border border-earth-200 bg-earth-50 px-3.5 text-sm text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-100"
            />
          </div>
        </div>

        <div className="rounded-xl border border-earth-200/80 bg-earth-50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-earth-900">Items</span>
            <button
              type="button"
              onClick={handleAddRow}
              className="inline-flex items-center gap-1 rounded-lg border border-brand-200 bg-white px-2.5 py-1 text-xs font-semibold text-brand-600 transition-colors hover:bg-brand-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Add item
            </button>
          </div>

          <div className="mt-3 space-y-2.5">
            {draftItems.map((row, idx) => (
              <div key={row.key} className="grid grid-cols-12 gap-2">
                <input
                  type="text"
                  aria-label={`Item ${idx + 1} name`}
                  value={row.name}
                  onChange={(e) =>
                    handleRowChange(row.key, "name", e.target.value)
                  }
                  placeholder="Item name (e.g. Basmati Rice or బియ్యం)"
                  maxLength={160}
                  className="indic-script col-span-12 h-9 rounded-lg border border-earth-200 bg-white px-3 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:outline-none sm:col-span-5"
                />
                <input
                  type="text"
                  aria-label={`Item ${idx + 1} category`}
                  value={row.categoryName}
                  onChange={(e) =>
                    handleRowChange(row.key, "categoryName", e.target.value)
                  }
                  placeholder="Category"
                  maxLength={80}
                  className="col-span-5 h-9 rounded-lg border border-earth-200 bg-white px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:outline-none sm:col-span-3"
                />
                <input
                  type="text"
                  aria-label={`Item ${idx + 1} quantity`}
                  value={row.quantity}
                  onChange={(e) =>
                    handleRowChange(row.key, "quantity", e.target.value)
                  }
                  placeholder="Qty"
                  maxLength={16}
                  className="col-span-3 h-9 rounded-lg border border-earth-200 bg-white px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:outline-none sm:col-span-2"
                />
                <div className="col-span-4 flex items-center gap-1.5 sm:col-span-2">
                  <input
                    type="text"
                    aria-label={`Item ${idx + 1} unit`}
                    value={row.unit}
                    onChange={(e) =>
                      handleRowChange(row.key, "unit", e.target.value)
                    }
                    placeholder="Unit"
                    maxLength={40}
                    className="h-9 w-full rounded-lg border border-earth-200 bg-white px-2.5 text-xs text-earth-900 placeholder:text-earth-400 focus:border-brand-600 focus:outline-none"
                  />
                  {draftItems.length > 1 && (
                    <button
                      type="button"
                      onClick={() => handleRemoveRow(row.key)}
                      aria-label={`Remove row ${idx + 1}`}
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-earth-200 bg-white text-earth-500 hover:border-sindoor-200 hover:text-sindoor-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {errorMsg && (
          <p role="alert" className="text-xs font-medium text-sindoor-600">
            {errorMsg}
          </p>
        )}

        <div className="flex justify-end">
          <Button type="submit" size="md" disabled={submitting}>
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Plus className="h-4 w-4" />
            )}
            <span>{submitting ? "Saving…" : "Save list"}</span>
          </Button>
        </div>
      </form>
    </div>
  );
}
