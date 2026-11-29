import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Loader2, Lock, Repeat, Trash2, X } from "lucide-react";
import type { ImportLabels } from "../../data/importLabels";
import { ApiError } from "../../services/authApi";
import { apiDeleteFormTemplate, apiPublishFormTemplate, apiUpdateFormTemplate } from "../../services/formsApi";
import type {
  FormFieldType,
  Labels,
  RawFieldDef,
  RawGroupDef,
  RawTemplateDef,
  StoredTemplateInfo,
} from "../../types/forms";
import { Sheet } from "./Sheet";

const FIELD_TYPES: FormFieldType[] = [
  "text",
  "integer",
  "decimal",
  "measurement",
  "date",
  "select",
  "multiselect",
  "boolean",
  "phone",
];

interface TemplateReviewSheetProps {
  template: StoredTemplateInfo | null;
  token: string;
  il: ImportLabels;
  onClose: () => void;
  /** Called after publish so the page can refresh templates and start a form. */
  onPublished: (key: string) => void;
  onDeleted: (key: string) => void;
  /** Main button text (defaults to "Looks right — start filling"). */
  publishLabel?: string;
}

/** The form's own language (first non-English label), if any. */
function localLanguage(def: RawTemplateDef): string | null {
  const scan = (labels: Labels | undefined) => Object.keys(labels ?? {}).find((k) => k !== "en") ?? null;
  const fromTitle = scan(def.title);
  if (fromTitle) return fromTitle;
  for (const s of def.sections) {
    const found = scan(s.title) ?? s.fields.map((f) => scan(f.label)).find(Boolean);
    if (found) return found;
  }
  return null;
}

function setLabel(labels: Labels, lang: string, text: string): Labels {
  return { ...labels, [lang]: text };
}

export function TemplateReviewSheet({
  template,
  token,
  il,
  onClose,
  onPublished,
  onDeleted,
  publishLabel,
}: TemplateReviewSheetProps) {
  const [def, setDef] = useState<RawTemplateDef | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<"publish" | "save" | "delete" | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setDef(template ? (JSON.parse(JSON.stringify(template.definition)) as RawTemplateDef) : null);
    setDirty(false);
    setError("");
  }, [template]);

  const local = useMemo(() => (def ? localLanguage(def) : null), [def]);

  if (!template || !def) return null;

  const update = (next: RawTemplateDef) => {
    setDef(next);
    setDirty(true);
  };

  const updateSection = (index: number, section: RawGroupDef) => {
    update({ ...def, sections: def.sections.map((s, i) => (i === index ? section : s)) });
  };

  const save = async (): Promise<boolean> => {
    if (!dirty) return true;
    try {
      const res = await apiUpdateFormTemplate(token, template.key, def);
      setDef(res.template.definition);
      setDirty(false);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save the changes.");
      return false;
    }
  };

  const handleClose = async () => {
    if (dirty && busy === null) {
      setBusy("save");
      await save();
      setBusy(null);
    }
    onClose();
  };

  const handlePublish = async () => {
    setBusy("publish");
    setError("");
    try {
      if (!(await save())) return;
      await apiPublishFormTemplate(token, template.key);
      onPublished(template.key);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start this form.");
    } finally {
      setBusy(null);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(il.confirmDelete)) return;
    setBusy("delete");
    try {
      await apiDeleteFormTemplate(token, template.key);
      onDeleted(template.key);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete this form.");
    } finally {
      setBusy(null);
    }
  };

  const questionCount = def.sections.reduce((n, s) => n + countFields(s), 0);

  return (
    <Sheet open title={il.reviewTitle} subtitle={template.source_filename ?? undefined} onClose={() => void handleClose()}>
      <div className="space-y-4 pb-4">
        <p className="indic-script text-sm text-earth-600">
          {template.source === "voice" ? il.reviewHintVoice : il.reviewHint}
        </p>

        <label className="block">
          <span className="indic-script mb-1 block text-xs font-semibold text-earth-500">{il.formName}</span>
          <input
            value={def.title.en ?? ""}
            onChange={(e) => update({ ...def, title: setLabel(def.title, "en", e.target.value) })}
            className="w-full rounded-xl border border-earth-200 px-3 py-2 text-base font-bold text-earth-900 focus:border-brand-500 focus:outline-none"
          />
          {local && (
            <input
              value={def.title[local] ?? ""}
              onChange={(e) => update({ ...def, title: setLabel(def.title, local, e.target.value) })}
              className="indic-script mt-1.5 w-full rounded-xl border border-earth-200 px-3 py-2 text-base text-earth-900 focus:border-brand-500 focus:outline-none"
            />
          )}
        </label>

        {template.notes.length > 0 && (
          <div className="rounded-2xl border border-haldi-200 bg-haldi-50 p-3">
            <p className="mb-1 flex items-center gap-1.5 text-sm font-semibold text-haldi-800">
              <AlertTriangle className="h-4 w-4" />
              <span className="indic-script">{il.notesTitle}</span>
            </p>
            <ul className="list-disc space-y-0.5 pl-5 text-sm text-haldi-900">
              {template.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </div>
        )}

        {def.sections.map((section, index) => (
          <GroupEditor
            key={section.key}
            group={section}
            local={local}
            il={il}
            depth={0}
            onChange={(g) => updateSection(index, g)}
          />
        ))}

        {error && <p className="rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">{error}</p>}
      </div>

      <div className="sticky -bottom-6 -mx-4 -mb-6 flex items-center gap-2 border-t border-earth-200 bg-white px-4 py-3 sm:-mx-6 sm:px-6">
        <button
          type="button"
          onClick={() => void handleDelete()}
          disabled={busy !== null}
          className="indic-script flex h-12 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-sindoor-600 hover:bg-sindoor-50 disabled:opacity-50"
        >
          {busy === "delete" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
          {il.deleteDraft}
        </button>
        <button
          type="button"
          onClick={() => void handlePublish()}
          disabled={busy !== null || questionCount === 0}
          className="indic-script flex h-12 flex-1 items-center justify-center gap-2 rounded-xl bg-brand-600 px-4 text-base font-bold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {busy === "publish" && <Loader2 className="h-5 w-5 animate-spin" />}
          {busy === "publish" ? il.publishing : busy === "save" ? il.saving : `${publishLabel ?? il.publishStart} (${questionCount})`}
        </button>
      </div>
    </Sheet>
  );
}

function countFields(group: RawGroupDef): number {
  return group.fields.length + (group.groups ?? []).reduce((n, g) => n + countFields(g), 0);
}

function GroupEditor({
  group,
  local,
  il,
  depth,
  onChange,
}: {
  group: RawGroupDef;
  local: string | null;
  il: ImportLabels;
  depth: number;
  onChange: (group: RawGroupDef) => void;
}) {
  const repeat = Boolean(group.repeat);
  const setField = (index: number, field: RawFieldDef | null) => {
    const fields = field === null ? group.fields.filter((_, i) => i !== index) : group.fields.map((f, i) => (i === index ? field : f));
    onChange({ ...group, fields });
  };

  return (
    <section className={`rounded-2xl border ${depth ? "border-dashed border-earth-300" : "border-earth-200"} bg-white p-3`}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="indic-script text-xs font-semibold uppercase text-earth-400">{il.section}</span>
        <input
          value={group.title.en ?? ""}
          onChange={(e) => onChange({ ...group, title: setLabel(group.title, "en", e.target.value) })}
          className="min-w-0 flex-1 rounded-lg border border-transparent px-2 py-1 text-base font-bold text-earth-900 hover:border-earth-200 focus:border-brand-500 focus:outline-none"
        />
        {local && group.title[local] !== undefined && (
          <span className="indic-script text-sm text-earth-500">{group.title[local]}</span>
        )}
      </div>

      <label className="mb-3 flex items-center gap-2 rounded-xl bg-brand-50/60 px-3 py-2 text-sm text-brand-800">
        <input
          type="checkbox"
          checked={repeat}
          onChange={(e) =>
            onChange({
              ...group,
              repeat: e.target.checked ? { min: 0, max: 30, item_label: group.repeat?.item_label ?? { en: "Item" } } : undefined,
            })
          }
          className="h-4 w-4 accent-brand-600"
        />
        <Repeat className="h-4 w-4" />
        <span className="indic-script font-medium">{il.repeats}</span>
        {repeat && (
          <input
            value={group.repeat?.item_label?.en ?? ""}
            placeholder={il.itemName}
            onChange={(e) =>
              onChange({
                ...group,
                repeat: { ...group.repeat, item_label: setLabel(group.repeat?.item_label ?? {}, "en", e.target.value) },
              })
            }
            className="ml-auto w-28 rounded-lg border border-brand-200 bg-white px-2 py-1 text-sm text-earth-900 focus:border-brand-500 focus:outline-none"
          />
        )}
      </label>

      <ul className="space-y-2">
        {group.fields.map((field, index) => (
          <FieldEditor key={field.key} field={field} local={local} il={il} onChange={(f) => setField(index, f)} />
        ))}
      </ul>

      {(group.groups ?? []).map((child, index) => (
        <div key={child.key} className="mt-3">
          <GroupEditor
            group={child}
            local={local}
            il={il}
            depth={depth + 1}
            onChange={(g) => onChange({ ...group, groups: (group.groups ?? []).map((c, i) => (i === index ? g : c)) })}
          />
        </div>
      ))}
    </section>
  );
}

function FieldEditor({
  field,
  local,
  il,
  onChange,
}: {
  field: RawFieldDef;
  local: string | null;
  il: ImportLabels;
  onChange: (field: RawFieldDef | null) => void;
}) {
  const hasChoices = field.type === "select" || field.type === "multiselect";
  return (
    <li className="rounded-xl border border-earth-100 bg-earth-50 p-2.5">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1 space-y-1">
          <input
            aria-label={il.question}
            value={field.label.en ?? ""}
            onChange={(e) => onChange({ ...field, label: setLabel(field.label, "en", e.target.value) })}
            className="w-full rounded-lg border border-earth-200 bg-white px-2 py-1.5 text-sm font-semibold text-earth-900 focus:border-brand-500 focus:outline-none"
          />
          {local && (
            <input
              aria-label={`${il.question} (${local})`}
              value={field.label[local] ?? ""}
              onChange={(e) => onChange({ ...field, label: setLabel(field.label, local, e.target.value) })}
              className="indic-script w-full rounded-lg border border-earth-200 bg-white px-2 py-1.5 text-sm text-earth-700 focus:border-brand-500 focus:outline-none"
            />
          )}
        </div>
        <button
          type="button"
          aria-label={il.removeQuestion}
          title={il.removeQuestion}
          onClick={() => onChange(null)}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600"
        >
          <Trash2 className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
        {field.sensitive ? (
          <span className="indic-script flex items-center gap-1 rounded-full bg-leaf-50 px-2 py-0.5 text-xs font-medium text-leaf-700">
            <Lock className="h-3 w-3" />
            {il.privacy}
          </span>
        ) : (
          <select
            value={field.type}
            onChange={(e) => {
              const type = e.target.value as FormFieldType;
              const next: RawFieldDef = { ...field, type };
              if ((type === "select" || type === "multiselect") && !(field.options?.length)) {
                next.options = [
                  { code: "OPTION_1", label: { en: "Option 1" } },
                  { code: "OPTION_2", label: { en: "Option 2" } },
                ];
              }
              onChange(next);
            }}
            className="indic-script rounded-lg border border-earth-200 bg-white px-2 py-1 text-sm text-earth-700"
          >
            {FIELD_TYPES.map((t) => (
              <option key={t} value={t}>
                {il.types[t] ?? t}
              </option>
            ))}
          </select>
        )}
        <label className="indic-script flex items-center gap-1.5 text-earth-600">
          <input
            type="checkbox"
            checked={Boolean(field.required)}
            onChange={(e) => onChange({ ...field, required: e.target.checked })}
            className="h-4 w-4 accent-brand-600"
          />
          {il.required}
        </label>
        {field.unit && <span className="text-xs text-earth-400">({field.unit})</span>}
      </div>

      {hasChoices && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {(field.options ?? []).map((option, index) => (
            <span
              key={option.code}
              className="indic-script flex items-center gap-1 rounded-full border border-earth-200 bg-white py-0.5 pl-2.5 pr-1 text-xs text-earth-700"
            >
              {option.label.en ?? option.code}
              {local && option.label[local] ? ` · ${option.label[local]}` : ""}
              {(field.options?.length ?? 0) > 2 && (
                <button
                  type="button"
                  aria-label="Remove choice"
                  onClick={() => onChange({ ...field, options: field.options?.filter((_, i) => i !== index) })}
                  className="flex h-4 w-4 items-center justify-center rounded-full text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600"
                >
                  <X className="h-3 w-3" />
                </button>
              )}
            </span>
          ))}
        </div>
      )}
    </li>
  );
}
