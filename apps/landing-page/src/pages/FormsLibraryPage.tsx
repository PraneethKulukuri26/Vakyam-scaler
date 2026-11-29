import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  ClipboardList,
  FileSpreadsheet,
  FileWarning,
  Loader2,
  Mic,
  Trash2,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { NewFormOptions } from "../components/forms/NewFormOptions";
import { TemplateReviewSheet } from "../components/workspace/TemplateReviewSheet";
import { getImportLabels } from "../data/importLabels";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../services/authApi";
import { apiDeleteFormTemplate, apiGetFormLibrary } from "../services/formsApi";
import type { FormTemplateDef, RawGroupDef, StoredTemplateInfo } from "../types/forms";

type LibraryForm = StoredTemplateInfo & { filled_count: number };
type BuiltinForm = FormTemplateDef & { filled_count: number };

function countQuestions(groups: RawGroupDef[]): number {
  return groups.reduce((n, g) => n + g.fields.length + countQuestions(g.groups ?? []), 0);
}

const SOURCE_ICON = { voice: Mic, document: Camera, xlsform: FileSpreadsheet, manual: ClipboardList };

/** The user's form library: make a form once (voice, photo/PDF, XLSForm), use it in every workspace. */
export function FormsLibraryPage() {
  const { token, user, isRestoring } = useAuth();
  const navigate = useNavigate();
  const il = useMemo(() => getImportLabels(user?.dictionary?.primary_language), [user?.dictionary?.primary_language]);
  const [forms, setForms] = useState<LibraryForm[]>([]);
  const [builtin, setBuiltin] = useState<BuiltinForm[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reviewKey, setReviewKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    try {
      const res = await apiGetFormLibrary(token);
      setForms(res.forms);
      setBuiltin(res.builtin);
      setError("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load your forms.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (isRestoring) return;
    if (!token || !user) {
      navigate("/login", { replace: true });
      return;
    }
    void load();
  }, [isRestoring, token, user, navigate, load]);

  if (isRestoring || !user || !token) return null;

  const drafts = forms.filter((f) => f.status === "draft");
  const published = forms.filter((f) => f.status === "published");
  const reviewing = forms.find((f) => f.key === reviewKey) ?? null;

  const sourceLabel = (source: string) =>
    source === "voice" ? il.fromVoice : source === "xlsform" ? il.fromXlsShort : il.fromPaper;

  const handleDelete = async (form: LibraryForm) => {
    if (!window.confirm(il.confirmDelete)) return;
    try {
      await apiDeleteFormTemplate(token, form.key);
      setForms((prev) => prev.filter((f) => f.key !== form.key));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete this form.");
    }
  };

  return (
    <main className="min-h-[calc(100vh-4rem)] bg-earth-50">
      <div className="mx-auto w-full max-w-2xl space-y-6 px-4 py-6">
        <header>
          <h1 className="indic-script text-2xl font-bold text-earth-900">{il.libraryTitle}</h1>
          <p className="indic-script mt-1 text-sm text-earth-500">{il.libraryHint}</p>
        </header>

        <section className="space-y-3">
          <h2 className="indic-script text-sm font-semibold text-earth-500">{il.newForm}</h2>
          <NewFormOptions
            token={token}
            il={il}
            onCreated={(template) => {
              setNotice("");
              setForms((prev) => [{ ...template, filled_count: 0 }, ...prev.filter((f) => f.key !== template.key)]);
              setReviewKey(template.key);
            }}
          />
        </section>

        {notice && (
          <p className="indic-script flex items-center gap-2 rounded-xl bg-leaf-50 p-3 text-sm font-medium text-leaf-800" role="status">
            <CheckCircle2 className="h-5 w-5 shrink-0" />
            {notice}
          </p>
        )}
        {error && (
          <p className="flex items-center gap-2 rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">
            <AlertCircle className="h-5 w-5 shrink-0" />
            {error}
          </p>
        )}

        {loading ? (
          <div className="flex justify-center py-8">
            <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
          </div>
        ) : (
          <>
            {drafts.length > 0 && (
              <section className="space-y-2">
                <h2 className="indic-script text-sm font-semibold text-haldi-700">{il.waitingReview}</h2>
                {drafts.map((form) => (
                  <button
                    key={form.key}
                    type="button"
                    onClick={() => setReviewKey(form.key)}
                    className="flex w-full items-center gap-4 rounded-2xl border border-haldi-200 bg-haldi-50/50 p-4 text-left hover:border-haldi-400"
                  >
                    <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-haldi-100 text-haldi-700">
                      <FileWarning className="h-6 w-6" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="indic-script block truncate text-base font-bold text-earth-900">{form.title}</span>
                      <span className="indic-script block text-sm text-haldi-800">
                        {il.reviewTitle} · {il.questionsCount.replace("{n}", String(countQuestions(form.definition.sections)))}
                      </span>
                    </span>
                  </button>
                ))}
              </section>
            )}

            <section className="space-y-2">
              <h2 className="indic-script text-sm font-semibold text-earth-500">{il.yourForms}</h2>
              {published.length === 0 && (
                <p className="indic-script rounded-2xl border border-dashed border-earth-300 bg-white p-5 text-center text-sm text-earth-500">
                  {il.noForms}
                </p>
              )}
              {published.map((form) => {
                const Icon = SOURCE_ICON[form.source] ?? ClipboardList;
                return (
                  <div key={form.key} className="flex items-center gap-4 rounded-2xl border border-earth-200 bg-white p-4">
                    <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-leaf-50 text-leaf-700">
                      <Icon className="h-6 w-6" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="indic-script block truncate text-base font-bold text-earth-900">{form.title}</span>
                      <span className="indic-script block text-sm text-earth-500">
                        {il.questionsCount.replace("{n}", String(countQuestions(form.definition.sections)))} ·{" "}
                        {sourceLabel(form.source)} · {il.filledTimes.replace("{n}", String(form.filled_count))}
                      </span>
                    </span>
                    {form.filled_count === 0 && (
                      <button
                        type="button"
                        aria-label={il.deleteDraft}
                        title={il.deleteDraft}
                        onClick={() => void handleDelete(form)}
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-earth-400 hover:bg-sindoor-50 hover:text-sindoor-600"
                      >
                        <Trash2 className="h-5 w-5" />
                      </button>
                    )}
                  </div>
                );
              })}
            </section>

            {builtin.length > 0 && (
              <section className="space-y-2">
                <h2 className="indic-script text-sm font-semibold text-earth-500">{il.builtIn}</h2>
                {builtin.map((form) => (
                  <div key={form.key} className="flex items-center gap-4 rounded-2xl border border-earth-200 bg-white/70 p-4">
                    <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-earth-100 text-earth-600">
                      <ClipboardList className="h-6 w-6" />
                    </span>
                    <span className="min-w-0">
                      <span className="indic-script block text-base font-bold text-earth-900">{form.title}</span>
                      <span className="indic-script block text-sm text-earth-500">
                        {form.description} · {il.filledTimes.replace("{n}", String(form.filled_count))}
                      </span>
                    </span>
                  </div>
                ))}
              </section>
            )}
          </>
        )}
      </div>

      <TemplateReviewSheet
        template={reviewing}
        token={token}
        il={il}
        publishLabel={il.saveForm}
        onClose={() => {
          setReviewKey(null);
          void load();
        }}
        onPublished={() => {
          setReviewKey(null);
          setNotice(il.savedEverywhere);
          void load();
        }}
        onDeleted={(key) => {
          setReviewKey(null);
          setForms((prev) => prev.filter((f) => f.key !== key));
        }}
      />
    </main>
  );
}
