import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { AlertCircle, ArrowLeft, BookOpen, Copy, Loader2, Mic, Plus, Share2, ShoppingCart } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { CreateSheet, type CreateStep } from "../components/workspace/CreateSheet";
import { FormSheet } from "../components/workspace/FormSheet";
import { TemplateReviewSheet } from "../components/workspace/TemplateReviewSheet";
import { CreditBookSheet } from "../components/khata/CreditBookSheet";
import { getKhataLabels, rupees } from "../data/khataLabels";
import { apiGetKhata } from "../services/khataApi";
import type { KhataBook } from "../types/khata";
import { getImportLabels } from "../data/importLabels";
import { ShareListSheet } from "../components/workspace/ShareListSheet";
import { Sheet } from "../components/workspace/Sheet";
import { ShoppingModeSheet } from "../components/workspace/ShoppingModeSheet";
import { WorkspaceListCard } from "../components/workspace/WorkspaceListCard";
import { WorkspaceTimeline } from "../components/workspace/WorkspaceTimeline";
import { getLanguageDisplay } from "../data/onboardingQuestions";
import { getWorkspaceLabels } from "../data/workspaceLabels";
import { useAuth } from "../hooks/useAuth";
import { ApiError } from "../services/authApi";
import {
  apiCreateForm,
  apiDeleteForm,
  apiListForms,
  apiListWorkspaceFormTemplates,
} from "../services/formsApi";
import { apiListPins, apiPinItem, apiUnpinItem, type PinItemType } from "../services/pinsApi";
import type { FormSubmissionSummary, FormTemplateDef, FormView, StoredTemplateInfo } from "../types/forms";
import {
  apiAddListItem,
  apiCancelProcessingRun,
  apiCreateWorkspaceList,
  apiDeleteListItem,
  apiDeleteProcessingRun,
  apiDeleteWorkspaceList,
  apiExportWorkspaceList,
  apiGetListRevisions,
  apiListUseCases,
  apiListWorkspaceLists,
  apiListWorkspaceProcessingRuns,
  apiRestoreListRevision,
  apiSubmitClarification,
  apiToggleListItemChecked,
} from "../services/workspaceApi";
import type { WorkspaceItem } from "../types/auth";
import type {
  ClarificationAnswerInput,
  InitialListItemInput,
  ProcessingRunArtifact,
  ProcessingRunResponse,
  UseCaseDescriptorItem,
  WorkspaceListArtifact,
} from "../types/workspace";

export function WorkspaceDetailPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const { token, user, isRestoring, fetchWorkspace } = useAuth();
  const navigate = useNavigate();

  const [workspace, setWorkspace] = useState<WorkspaceItem | null>(null);
  const [useCases, setUseCases] = useState<UseCaseDescriptorItem[]>([]);
  const [lists, setLists] = useState<WorkspaceListArtifact[]>([]);
  const [runs, setRuns] = useState<ProcessingRunArtifact[]>([]);
  const [formTemplates, setFormTemplates] = useState<FormTemplateDef[]>([]);
  const [forms, setForms] = useState<FormSubmissionSummary[]>([]);
  const [openFormId, setOpenFormId] = useState<string | null>(null);
  const [creatingFormKey, setCreatingFormKey] = useState<string | null>(null);
  const [templateDrafts, setTemplateDrafts] = useState<StoredTemplateInfo[]>([]);
  const [reviewKey, setReviewKey] = useState<string | null>(null);
  const [pinnedKeys, setPinnedKeys] = useState<string[]>([]);
  const [khataOpen, setKhataOpen] = useState(false);
  const [khataBook, setKhataBook] = useState<KhataBook | null>(null);

  const [selectedUseCaseId, setSelectedUseCaseId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [createStep, setCreateStep] = useState<CreateStep>("choose");
  const [voiceTargetList, setVoiceTargetList] = useState<WorkspaceListArtifact | null>(null);
  const [openListId, setOpenListId] = useState<string | null>(null);
  const [shareListId, setShareListId] = useState<string | null>(null);
  const [shoppingListId, setShoppingListId] = useState<string | null>(null);
  const [copyingListId, setCopyingListId] = useState<string | null>(null);
  const [isClarifying, setIsClarifying] = useState(false);

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [actionError, setActionError] = useState("");

  const labels = useMemo(
    () => getWorkspaceLabels(user?.dictionary?.primary_language),
    [user?.dictionary?.primary_language],
  );
  const khataLabels = useMemo(
    () => getKhataLabels(user?.dictionary?.primary_language),
    [user?.dictionary?.primary_language],
  );
  const importLabels = useMemo(
    () => getImportLabels(user?.dictionary?.primary_language),
    [user?.dictionary?.primary_language],
  );

  useEffect(() => {
    if (isRestoring) return;
    if (!user || !token) {
      navigate("/login", { replace: true });
      return;
    }
    if (!user.onboarding_completed) {
      navigate("/onboarding", { replace: true });
      return;
    }
    if (!workspaceId) {
      navigate("/workspace", { replace: true });
      return;
    }

    let active = true;
    setLoading(true);
    Promise.all([
      fetchWorkspace(workspaceId),
      apiListUseCases(token),
      apiListWorkspaceLists(token, workspaceId),
      apiListWorkspaceProcessingRuns(token, workspaceId),
    ])
      .then(([ws, ucRes, listRes, runsRes]) => {
        if (!active) return;
        setWorkspace(ws);
        setUseCases(ucRes.use_cases);
        setLists(listRes.lists);
        setRuns(runsRes.runs);
        // Forms load alongside; a failure here must not block lists.
        Promise.all([apiListWorkspaceFormTemplates(token, workspaceId), apiListForms(token, workspaceId)])
          .then(([templatesRes, formsRes]) => {
            if (!active) return;
            setFormTemplates(templatesRes.templates);
            setTemplateDrafts(templatesRes.drafts);
            setForms(formsRes.forms);
          })
          .catch(() => {});
        apiGetKhata(token, workspaceId)
          .then((book) => {
            if (active) setKhataBook(book);
          })
          .catch(() => {});
        apiListPins(token, workspaceId)
          .then((res) => {
            if (active) setPinnedKeys(res.pins.map((p) => `${p.item_type}:${p.item_id}`));
          })
          .catch(() => {});
        setSelectedUseCaseId((prev) => {
          if (prev && ucRes.use_cases.some((u) => u.id === prev && u.enabled)) return prev;
          const firstEnabled = ucRes.use_cases.find((u) => u.enabled) ?? ucRes.use_cases[0];
          return firstEnabled ? firstEnabled.id : null;
        });
        setErrorMsg("");
      })
      .catch((err) => {
        if (active) {
          setErrorMsg(err instanceof ApiError ? err.message : "Could not open this workspace.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [workspaceId, token, user, isRestoring, fetchWorkspace, navigate]);

  const upsertList = useCallback((updated: WorkspaceListArtifact) => {
    setLists((prev) =>
      prev.some((item) => item.list_id === updated.list_id)
        ? prev.map((item) => (item.list_id === updated.list_id ? updated : item))
        : [updated, ...prev],
    );
    setVoiceTargetList((prev) => (prev && prev.list_id === updated.list_id ? updated : prev));
  }, []);

  const refreshRuns = useCallback(async () => {
    if (!token || !workspaceId) return;
    try {
      const runsRes = await apiListWorkspaceProcessingRuns(token, workspaceId);
      setRuns(runsRes.runs);
    } catch {
      // Non-fatal: the timeline keeps showing the last known runs.
    }
  }, [token, workspaceId]);

  const handleRunCompleted = useCallback(
    (response: ProcessingRunResponse) => {
      if (response.applied_list) upsertList(response.applied_list);
      setRuns((prev) => [
        response.run,
        ...prev.filter((run) => run.run_id !== response.run.run_id),
      ]);
      void refreshRuns();
    },
    [upsertList, refreshRuns],
  );

  const handleTimelineClarification = useCallback(
    async (runId: string, answers: ClarificationAnswerInput[]) => {
      if (!token) return;
      setIsClarifying(true);
      setActionError("");
      try {
        handleRunCompleted(await apiSubmitClarification(token, runId, answers));
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not send your answer.");
      } finally {
        setIsClarifying(false);
      }
    },
    [token, handleRunCompleted],
  );

  const handleTimelineCancel = useCallback(
    async (runId: string) => {
      if (!token) return;
      setIsClarifying(true);
      setActionError("");
      try {
        handleRunCompleted(await apiCancelProcessingRun(token, runId));
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not cancel.");
      } finally {
        setIsClarifying(false);
      }
    },
    [token, handleRunCompleted],
  );

  const handleCreateList = useCallback(
    async (payload: { title: string; description: string | null; items: InitialListItemInput[] }) => {
      if (!token || !workspaceId) return;
      setActionError("");
      const res = await apiCreateWorkspaceList(token, workspaceId, payload);
      setLists((prev) => [res.list, ...prev]);
    },
    [token, workspaceId],
  );

  const handleAddItem = useCallback(
    async (
      targetList: WorkspaceListArtifact,
      payload: { name: string; categoryName: string; quantity: string; unit: string },
    ) => {
      if (!token) return;
      const res = await apiAddListItem(token, targetList.list_id, {
        expected_revision: targetList.revision,
        name: payload.name,
        category_name: payload.categoryName,
        quantity: payload.quantity || null,
        unit: payload.unit || null,
      });
      upsertList(res.list);
    },
    [token, upsertList],
  );

  const handleToggleItem = useCallback(
    async (targetList: WorkspaceListArtifact, itemId: string, checked: boolean) => {
      if (!token) return;
      setActionError("");
      try {
        const res = await apiToggleListItemChecked(
          token,
          targetList.list_id,
          itemId,
          targetList.revision,
          checked,
        );
        upsertList(res.list);
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not update item.");
      }
    },
    [token, upsertList],
  );

  const handleDeleteItem = useCallback(
    async (targetList: WorkspaceListArtifact, itemId: string) => {
      if (!token) return;
      setActionError("");
      try {
        const res = await apiDeleteListItem(token, targetList.list_id, itemId, targetList.revision);
        upsertList(res.list);
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not remove item.");
      }
    },
    [token, upsertList],
  );

  const handleDeleteList = useCallback(
    async (listId: string): Promise<boolean> => {
      if (!token) return false;
      setActionError("");
      try {
        await apiDeleteWorkspaceList(token, listId);
        setLists((prev) => prev.filter((item) => item.list_id !== listId));
        setVoiceTargetList((prev) => (prev?.list_id === listId ? null : prev));
        setRuns((prev) =>
          prev.filter((run) => run.applied_list_id !== listId && run.target_list_id !== listId),
        );
        setOpenListId(null);
        return true;
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not delete list.");
        return false;
      }
    },
    [token],
  );

  const handleDeleteRun = useCallback(
    async (runId: string) => {
      if (!token) return;
      setActionError("");
      try {
        await apiDeleteProcessingRun(token, runId);
        setRuns((prev) => prev.filter((run) => run.run_id !== runId));
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not delete this.");
      }
    },
    [token],
  );

  const handleDeleteListFromTimeline = useCallback(
    async (listId: string, runIds: string[]) => {
      const deleted = await handleDeleteList(listId);
      if (!deleted || !token) return;
      // Also remove the voice entries for this list so their recordings are deleted.
      await Promise.allSettled(runIds.map((runId) => apiDeleteProcessingRun(token, runId)));
    },
    [handleDeleteList, token],
  );

  const handleExportList = useCallback(
    async (listId: string, format: "md" | "csv" | "json") => {
      if (!token) return;
      setActionError("");
      try {
        const { content, filename } = await apiExportWorkspaceList(token, listId, format);
        const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not export list.");
      }
    },
    [token],
  );

  const handleLoadRevisions = useCallback(
    async (listId: string) => {
      if (!token) return [];
      return (await apiGetListRevisions(token, listId)).revisions;
    },
    [token],
  );

  const handleRestoreRevision = useCallback(
    async (targetList: WorkspaceListArtifact, revisionId: string) => {
      if (!token) return;
      const res = await apiRestoreListRevision(
        token,
        targetList.list_id,
        revisionId,
        targetList.revision,
      );
      upsertList(res.list);
    },
    [token, upsertList],
  );

  const openSpeak = useCallback(
    (target: WorkspaceListArtifact | null) => {
      setVoiceTargetList(target);
      setSelectedUseCaseId((prev) => {
        if (target) return "CREATE_LIST";
        if (prev && useCases.some((u) => u.id === prev && u.enabled)) return prev;
        return useCases.find((u) => u.enabled)?.id ?? null;
      });
      setCreateStep("voice");
      setOpenListId(null);
      setCreateOpen(true);
    },
    [useCases],
  );

  /** "Same as last time": copy a list with every item unticked, then speak any changes. */
  const handleOrderAgain = useCallback(
    async (source: WorkspaceListArtifact) => {
      if (!token || !workspaceId) return;
      setActionError("");
      setCopyingListId(source.list_id);
      try {
        const date = new Date().toLocaleDateString(labels.locale, { day: "numeric", month: "short" });
        const res = await apiCreateWorkspaceList(token, workspaceId, {
          title: `${source.title} · ${date}`.slice(0, 120),
          description: source.description,
          items: source.categories.flatMap((category) =>
            category.items.map((item) => ({
              name: item.name,
              original_name: item.original_name,
              category_name: category.name,
              quantity: item.quantity,
              unit: item.unit,
              description: item.description,
              checked: false,
            })),
          ),
        });
        setLists((prev) => [res.list, ...prev]);
        openSpeak(res.list);
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not copy the list.");
        setOpenListId(null);
      } finally {
        setCopyingListId(null);
      }
    },
    [token, workspaceId, labels.locale, openSpeak],
  );

  const handlePickForm = useCallback(
    async (templateKey: string) => {
      if (!token || !workspaceId) return;
      setCreatingFormKey(templateKey);
      setActionError("");
      try {
        const view = await apiCreateForm(token, workspaceId, templateKey);
        setForms((prev) => [view.submission, ...prev]);
        setCreateOpen(false);
        setOpenFormId(view.submission.submission_id);
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not start the form.");
      } finally {
        setCreatingFormKey(null);
      }
    },
    [token, workspaceId],
  );

  const refreshTemplates = useCallback(async () => {
    if (!token || !workspaceId) return;
    const res = await apiListWorkspaceFormTemplates(token, workspaceId);
    setFormTemplates(res.templates);
    setTemplateDrafts(res.drafts);
  }, [token, workspaceId]);

  const handleDraftCreated = useCallback((template: StoredTemplateInfo) => {
    setTemplateDrafts((prev) => [template, ...prev.filter((d) => d.key !== template.key)]);
    setCreateOpen(false);
    setReviewKey(template.key);
  }, []);

  const handleTemplatePublished = useCallback(
    async (key: string) => {
      setReviewKey(null);
      setTemplateDrafts((prev) => prev.filter((d) => d.key !== key));
      await refreshTemplates().catch(() => {});
      await handlePickForm(key);
    },
    [refreshTemplates, handlePickForm],
  );

  const handleFormChanged = useCallback((view: FormView) => {
    setForms((prev) =>
      prev.some((f) => f.submission_id === view.submission.submission_id)
        ? prev.map((f) => (f.submission_id === view.submission.submission_id ? view.submission : f))
        : [view.submission, ...prev],
    );
  }, []);

  const handleTogglePin = useCallback(
    async (itemType: PinItemType, itemId: string, pin: boolean) => {
      if (!token || !workspaceId) return;
      const key = `${itemType}:${itemId}`;
      // Optimistic: move the card right away, roll back if the server says no.
      setPinnedKeys((prev) => (pin ? [key, ...prev.filter((k) => k !== key)] : prev.filter((k) => k !== key)));
      setActionError("");
      try {
        if (pin) await apiPinItem(token, workspaceId, itemType, itemId);
        else await apiUnpinItem(token, workspaceId, itemType, itemId);
      } catch (err) {
        setPinnedKeys((prev) => (pin ? prev.filter((k) => k !== key) : [key, ...prev]));
        setActionError(err instanceof ApiError ? err.message : "Could not change the pin.");
      }
    },
    [token, workspaceId],
  );

  const handleDeleteForm = useCallback(
    async (submissionId: string) => {
      if (!token) return;
      setActionError("");
      try {
        await apiDeleteForm(token, submissionId);
        setForms((prev) => prev.filter((f) => f.submission_id !== submissionId));
      } catch (err) {
        setActionError(err instanceof ApiError ? err.message : "Could not delete the form.");
      }
    },
    [token],
  );

  const openCreateChooser = useCallback(() => {
    setVoiceTargetList(null);
    setCreateStep("choose");
    setCreateOpen(true);
  }, []);

  const closeCreate = useCallback(() => {
    setCreateOpen(false);
    setVoiceTargetList(null);
  }, []);

  if (isRestoring || !user || !token || !workspaceId) return null;

  const { t, en, isNative } = labels;
  const openList = lists.find((l) => l.list_id === openListId) ?? null;
  const shareList = lists.find((l) => l.list_id === shareListId) ?? null;
  const shoppingList = lists.find((l) => l.list_id === shoppingListId) ?? null;
  const languageCode = user.dictionary?.primary_language;

  return (
    <main className="flex min-h-[calc(100vh-4rem)] flex-col bg-earth-50">
      {loading ? (
        <div className="flex flex-1 items-center justify-center gap-2 text-sm text-earth-500">
          <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
        </div>
      ) : errorMsg || !workspace ? (
        <div className="mx-auto mt-10 w-full max-w-2xl px-4">
          <div className="rounded-2xl border border-sindoor-200 bg-white p-6">
            <p className="flex items-start gap-2.5 text-sm font-medium text-sindoor-700">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
              <span>{errorMsg || "Workspace could not be loaded."}</span>
            </p>
            <div className="mt-4">
              <Button variant="secondary" size="sm" to="/workspace">
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* Header */}
          {/* Sits just below the site navbar, which is itself sticky (h-16). */}
          <div className="sticky top-16 z-20 border-b border-earth-200/70 bg-white ">
            <div className="mx-auto flex w-full max-w-2xl items-center gap-2 px-3 py-2.5">
              <button
                type="button"
                onClick={() => navigate("/workspace")}
                aria-label="Back to workspaces"
                className="flex h-11 w-11 items-center justify-center rounded-full text-earth-700 hover:bg-earth-100"
              >
                <ArrowLeft className="h-5 w-5" />
              </button>
              <div className="min-w-0 flex-1">
                <h1 className="truncate text-lg font-bold text-earth-900">{workspace.name}</h1>
                {languageCode && (
                  <p className="indic-script truncate text-xs text-earth-500">
                    {getLanguageDisplay(languageCode)}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Timeline */}
          <div className="mx-auto w-full max-w-2xl flex-1 px-4 pb-6 pt-2">
            {actionError && (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2 rounded-xl border border-sindoor-200 bg-sindoor-50 px-4 py-3 text-sm text-sindoor-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{actionError}</span>
              </div>
            )}
            {khataBook && khataBook.totals.customer_count > 0 && (
              <button
                type="button"
                onClick={() => setKhataOpen(true)}
                className="mt-3 flex w-full items-center gap-3 rounded-2xl border border-sindoor-100 bg-white p-4 text-left shadow-sm hover:border-sindoor-300"
              >
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-sindoor-50 text-sindoor-600">
                  <BookOpen className="h-6 w-6" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="indic-script block text-base font-bold text-earth-900">{khataLabels.title}</span>
                  <span className="indic-script block text-sm text-earth-500">
                    {khataBook.totals.customers_owing} {khataLabels.people} · {khataLabels.todayReceived}{" "}
                    {rupees(khataBook.totals.today_payment_paise)}
                  </span>
                </span>
                <span className="text-right">
                  <span className="block text-xl font-bold text-sindoor-600">
                    {rupees(khataBook.totals.outstanding_paise)}
                  </span>
                  <span className="indic-script block text-[11px] text-earth-400">{khataLabels.toReceive}</span>
                </span>
              </button>
            )}
            <WorkspaceTimeline
              runs={runs}
              lists={lists}
              labels={labels}
              isClarifying={isClarifying}
              onOpenList={setOpenListId}
              onSubmitClarification={handleTimelineClarification}
              onCancelRun={handleTimelineCancel}
              onDeleteRun={handleDeleteRun}
              onDeleteList={handleDeleteListFromTimeline}
              voiceAnswer={{ token, workspaceId }}
              forms={forms}
              onOpenForm={setOpenFormId}
              onDeleteForm={handleDeleteForm}
              pinnedKeys={pinnedKeys}
              onTogglePin={(type, id, pin) => void handleTogglePin(type, id, pin)}
            />
          </div>

          {/* Thumb-reach action bar */}
          <div className="sticky bottom-0 z-20 border-t border-earth-200/70 bg-white ">
            <div className="mx-auto flex w-full max-w-2xl items-center gap-3 px-4 py-3">
              <button
                type="button"
                onClick={() => openSpeak(null)}
                disabled={!selectedUseCaseId}
                className="flex h-14 flex-1 items-center justify-center gap-2.5 rounded-full bg-brand-600 text-white transition-transform hover:bg-brand-700 active:scale-[0.98] disabled:opacity-50"
              >
                <Mic className="h-6 w-6" />
                <span className="flex flex-col items-start leading-tight">
                  <span className="indic-script text-lg font-bold">{t.speak}</span>
                  {isNative && <span className="text-[11px] text-brand-100">{en.speak}</span>}
                </span>
              </button>
              <button
                type="button"
                onClick={openCreateChooser}
                aria-label={`${t.create} (${en.create})`}
                className="flex h-14 w-14 items-center justify-center rounded-full border border-earth-200 bg-white text-earth-700 hover:border-brand-300 hover:text-brand-600"
              >
                <Plus className="h-7 w-7" />
              </button>
            </div>
          </div>


          <Sheet
            open={Boolean(openList)}
            title={openList?.title ?? ""}
            onClose={() => setOpenListId(null)}
          >
            {openList && (
              <>
                <button
                  type="button"
                  onClick={() => openSpeak(openList)}
                  className="mb-4 flex h-14 w-full items-center justify-center gap-2.5 rounded-full bg-brand-600 text-white hover:bg-brand-700"
                >
                  <Mic className="h-6 w-6" />
                  <span className="indic-script text-base font-bold">{t.speakToUpdate}</span>
                </button>
                <div className="mb-4 grid grid-cols-3 gap-2">
                  <ListAction
                    icon={<ShoppingCart className="h-5 w-5" />}
                    label={t.shopping}
                    onClick={() => {
                      setShoppingListId(openList.list_id);
                      setOpenListId(null);
                    }}
                  />
                  <ListAction
                    icon={<Share2 className="h-5 w-5" />}
                    label={t.share}
                    onClick={() => {
                      setShareListId(openList.list_id);
                      setOpenListId(null);
                    }}
                  />
                  <ListAction
                    icon={
                      copyingListId === openList.list_id ? (
                        <Loader2 className="h-5 w-5 animate-spin" />
                      ) : (
                        <Copy className="h-5 w-5" />
                      )
                    }
                    label={t.orderAgain}
                    disabled={copyingListId !== null}
                    onClick={() => void handleOrderAgain(openList)}
                  />
                </div>
                <WorkspaceListCard
                  compact
                  list={openList}
                  onSelectVoiceTarget={(target) => openSpeak(target)}
                  onAddItem={handleAddItem}
                  onToggleItem={handleToggleItem}
                  onDeleteItem={handleDeleteItem}
                  onExportList={handleExportList}
                  onDeleteList={handleDeleteList}
                  onLoadRevisions={handleLoadRevisions}
                  onRestoreRevision={handleRestoreRevision}
                />
              </>
            )}
          </Sheet>

          <ShareListSheet list={shareList} labels={labels} onClose={() => setShareListId(null)} />

          <ShoppingModeSheet
            list={shoppingList}
            labels={labels}
            onToggle={handleToggleItem}
            onSpeak={(target) => openSpeak(target)}
            onClose={() => setShoppingListId(null)}
          />

          {/* Rendered last so voice capture opens on top of the shopping view. */}
          <CreateSheet
            open={createOpen}
            step={createStep}
            onStepChange={setCreateStep}
            onClose={closeCreate}
            token={token}
            workspaceId={workspaceId}
            workspaceName={workspace.name}
            labels={labels}
            useCases={useCases}
            selectedUseCaseId={selectedUseCaseId}
            onSelectUseCase={setSelectedUseCaseId}
            targetList={voiceTargetList}
            onRunCompleted={handleRunCompleted}
            onCreateList={handleCreateList}
            formTemplates={formTemplates}
            creatingFormKey={creatingFormKey}
            onPickForm={(key) => void handlePickForm(key)}
            il={importLabels}
            drafts={templateDrafts}
            onDraftCreated={handleDraftCreated}
            onOpenCreditBook={() => {
              setCreateOpen(false);
              setKhataOpen(true);
            }}
            creditBookLabels={{ title: khataLabels.title, hint: khataLabels.hint }}
            onOpenDraft={(key) => {
              setCreateOpen(false);
              setReviewKey(key);
            }}
          />

          <CreditBookSheet
            open={khataOpen}
            token={token}
            workspaceId={workspaceId}
            locale={labels.locale}
            kl={khataLabels}
            shopName={workspace.name}
            onClose={() => setKhataOpen(false)}
            onBookChange={setKhataBook}
          />

          <TemplateReviewSheet
            template={templateDrafts.find((d) => d.key === reviewKey) ?? null}
            token={token}
            il={importLabels}
            onClose={() => {
              setReviewKey(null);
              void refreshTemplates().catch(() => {});
            }}
            onPublished={(key) => void handleTemplatePublished(key)}
            onDeleted={(key) => {
              setReviewKey(null);
              setTemplateDrafts((prev) => prev.filter((d) => d.key !== key));
            }}
          />

          <FormSheet
            submissionId={openFormId}
            token={token}
            workspaceId={workspaceId}
            labels={labels}
            language={languageCode ?? null}
            onClose={() => setOpenFormId(null)}
            onChanged={handleFormChanged}
          />
        </>
      )}
    </main>
  );
}

function ListAction({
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
      className="flex h-16 flex-col items-center justify-center gap-1 rounded-2xl border border-earth-200 bg-white text-earth-700 hover:border-brand-300 hover:text-brand-600 disabled:opacity-60"
    >
      {icon}
      <span className="indic-script text-xs font-semibold">{label}</span>
    </button>
  );
}
