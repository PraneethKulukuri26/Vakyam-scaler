import { Link } from "react-router-dom";
import { BookOpen, ClipboardList, FileWarning, Library, ListChecks, Loader2, Mic, PenLine, Scissors, Users } from "lucide-react";
import { NewFormOptions } from "../forms/NewFormOptions";
import type { ImportLabels } from "../../data/importLabels";
import type { LocalizedLabels } from "../../data/workspaceLabels";
import type { FormTemplateDef, StoredTemplateInfo } from "../../types/forms";
import type {
  InitialListItemInput,
  ProcessingRunResponse,
  UseCaseDescriptorItem,
  WorkspaceListArtifact,
} from "../../types/workspace";
import { CreateListPanel } from "./CreateListPanel";
import { Sheet } from "./Sheet";
import { VoiceRecorderPanel } from "./VoiceRecorderPanel";

export type CreateStep = "choose" | "voice" | "type";

interface CreateSheetProps {
  open: boolean;
  step: CreateStep;
  onStepChange: (step: CreateStep) => void;
  onClose: () => void;
  token: string;
  workspaceId: string;
  workspaceName: string;
  labels: LocalizedLabels;
  useCases: UseCaseDescriptorItem[];
  selectedUseCaseId: string | null;
  onSelectUseCase: (useCaseId: string) => void;
  /** When set, the voice step updates this list instead of creating a new one. */
  targetList: WorkspaceListArtifact | null;
  onRunCompleted: (response: ProcessingRunResponse) => void;
  onCreateList: (payload: {
    title: string;
    description: string | null;
    items: InitialListItemInput[];
  }) => Promise<void>;
  /** Voice-fillable form templates shown under the list option. */
  formTemplates: FormTemplateDef[];
  creatingFormKey: string | null;
  onPickForm: (templateKey: string) => void;
  /** Bring a new form from a photo/PDF or an XLSForm, and drafts waiting for review. */
  il: ImportLabels;
  drafts: StoredTemplateInfo[];
  onDraftCreated: (template: StoredTemplateInfo) => void;
  onOpenDraft: (key: string) => void;
  /** Opens the voice credit book (udhaar khata). */
  onOpenCreditBook?: () => void;
  creditBookLabels?: { title: string; hint: string };
}

const FORM_ICONS: Record<string, typeof Users> = { users: Users, scissors: Scissors };

function describeUseCase(uc: UseCaseDescriptorItem, labels: LocalizedLabels) {
  if (uc.id === "CREATE_LIST") {
    return { title: labels.t.list, hint: labels.t.listHint, english: labels.en.list };
  }
  return { title: uc.name, hint: uc.description, english: uc.name };
}

export function CreateSheet({
  open,
  step,
  onStepChange,
  onClose,
  token,
  workspaceId,
  workspaceName,
  labels,
  useCases,
  selectedUseCaseId,
  onSelectUseCase,
  targetList,
  onRunCompleted,
  onCreateList,
  formTemplates,
  creatingFormKey,
  onPickForm,
  il,
  drafts,
  onDraftCreated,
  onOpenDraft,
  onOpenCreditBook,
  creditBookLabels,
}: CreateSheetProps) {
  const { t, en, isNative } = labels;
  const selected = useCases.find((u) => u.id === selectedUseCaseId) ?? null;

  if (step === "choose" || !selected) {
    return (
      <Sheet open={open} title={t.whatToCreate} subtitle={isNative ? en.whatToCreate : undefined} onClose={onClose}>
        <div className="space-y-3">
          {useCases.map((uc) => {
            const display = describeUseCase(uc, labels);
            return (
              <button
                key={uc.id}
                type="button"
                disabled={!uc.enabled}
                onClick={() => {
                  onSelectUseCase(uc.id);
                  onStepChange("voice");
                }}
                className="flex w-full items-center gap-4 rounded-2xl border border-earth-200 bg-white p-4 text-left transition-colors hover:border-brand-600 hover:bg-brand-50/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50"
              >
                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
                  <ListChecks className="h-7 w-7" />
                </span>
                <span className="min-w-0">
                  <span className="indic-script block text-lg font-bold text-earth-900">
                    {display.title}
                  </span>
                  <span className="indic-script block text-sm text-earth-500">{display.hint}</span>
                  {isNative && display.english !== display.title && (
                    <span className="block text-xs text-earth-400">{display.english}</span>
                  )}
                </span>
              </button>
            );
          })}

          {onOpenCreditBook && creditBookLabels && (
            <button
              type="button"
              onClick={onOpenCreditBook}
              className="flex w-full items-center gap-4 rounded-2xl border border-earth-200 bg-white p-4 text-left transition-colors hover:border-brand-600 hover:bg-brand-50/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            >
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-sindoor-50 text-sindoor-600">
                <BookOpen className="h-7 w-7" />
              </span>
              <span className="min-w-0">
                <span className="indic-script block text-lg font-bold text-earth-900">{creditBookLabels.title}</span>
                <span className="indic-script block text-sm text-earth-500">{creditBookLabels.hint}</span>
              </span>
            </button>
          )}

          {formTemplates.length > 0 && (
            <p className="indic-script pt-2 text-sm font-semibold text-earth-500">
              {t.form} · {t.formHint}
            </p>
          )}
          {formTemplates.map((template) => {
            const Icon = FORM_ICONS[template.icon] ?? ClipboardList;
            const busy = creatingFormKey === template.key;
            return (
              <button
                key={template.key}
                type="button"
                disabled={creatingFormKey !== null}
                onClick={() => onPickForm(template.key)}
                className="flex w-full items-center gap-4 rounded-2xl border border-earth-200 bg-white p-4 text-left transition-colors hover:border-brand-600 hover:bg-brand-50/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-60"
              >
                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-leaf-50 text-leaf-700">
                  {busy ? <Loader2 className="h-7 w-7 animate-spin" /> : <Icon className="h-7 w-7" />}
                </span>
                <span className="min-w-0">
                  <span className="indic-script block text-lg font-bold text-earth-900">{template.title}</span>
                  <span className="indic-script block text-sm text-earth-500">{template.description}</span>
                  {isNative && template.titles.en && template.titles.en !== template.title && (
                    <span className="block text-xs text-earth-400">{template.titles.en}</span>
                  )}
                </span>
              </button>
            );
          })}

          {drafts.length > 0 && (
            <p className="indic-script pt-2 text-sm font-semibold text-haldi-700">{il.waitingReview}</p>
          )}
          {drafts.map((draft) => (
            <button
              key={draft.key}
              type="button"
              onClick={() => onOpenDraft(draft.key)}
              className="flex w-full items-center gap-4 rounded-2xl border border-haldi-200 bg-haldi-50/50 p-4 text-left transition-colors hover:border-haldi-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-haldi-500"
            >
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-haldi-100 text-haldi-700">
                <FileWarning className="h-7 w-7" />
              </span>
              <span className="min-w-0">
                <span className="indic-script block truncate text-lg font-bold text-earth-900">{draft.title}</span>
                <span className="indic-script block text-sm text-haldi-800">{il.reviewTitle}</span>
              </span>
            </button>
          ))}

          <div className="flex items-center justify-between pt-2">
            <p className="indic-script text-sm font-semibold text-earth-500">{il.newForm}</p>
            <Link to="/forms" className="indic-script flex items-center gap-1 text-sm font-medium text-brand-600 hover:underline">
              <Library className="h-4 w-4" />
              {il.manageForms}
            </Link>
          </div>
          <NewFormOptions token={token} il={il} onCreated={onDraftCreated} />
        </div>
      </Sheet>
    );
  }

  const display = describeUseCase(selected, labels);
  const title = targetList ? targetList.title : display.title;

  return (
    <Sheet
      open={open}
      title={title}
      subtitle={targetList ? t.speakToUpdate : workspaceName}
      onClose={onClose}
      onBack={targetList ? undefined : () => onStepChange(step === "type" ? "voice" : "choose")}
    >
      {step === "voice" ? (
        <>
          <VoiceRecorderPanel
            key={`${selected.id}-${targetList?.list_id ?? "new"}`}
            token={token}
            workspaceId={workspaceId}
            useCase={selected}
            labels={labels}
            targetList={targetList}
            onRunCompleted={onRunCompleted}
            onDone={onClose}
          />
          {!targetList && selected.id === "CREATE_LIST" && (
            <button
              type="button"
              onClick={() => onStepChange("type")}
              className="indic-script mx-auto mt-4 flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:underline"
            >
              <PenLine className="h-4 w-4" />
              {t.typeInstead}
            </button>
          )}
        </>
      ) : (
        <>
          <CreateListPanel
            compact
            useCase={selected}
            workspaceName={workspaceName}
            onCreateList={async (payload) => {
              await onCreateList(payload);
              onClose();
            }}
          />
          <button
            type="button"
            onClick={() => onStepChange("voice")}
            className="indic-script mx-auto mt-4 flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:underline"
          >
            <Mic className="h-4 w-4" />
            {t.speak}
          </button>
        </>
      )}
    </Sheet>
  );
}
