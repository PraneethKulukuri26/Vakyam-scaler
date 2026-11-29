export type Labels = Record<string, string>;

export type FormFieldType =
  | "text"
  | "integer"
  | "decimal"
  | "measurement"
  | "date"
  | "select"
  | "multiselect"
  | "boolean"
  | "phone";

export interface FormOptionDef {
  code: string;
  labels: Labels;
}

export interface VisibleIfDef {
  field: string;
  in: string[];
}

export interface FormFieldDef {
  key: string;
  type: FormFieldType;
  labels: Labels;
  required: boolean;
  min: number | null;
  max: number | null;
  unit: string | null;
  sensitive: boolean;
  visible_if: VisibleIfDef | null;
  options: FormOptionDef[];
}

export interface FormGroupDef {
  key: string;
  labels: Labels;
  repeat: boolean;
  min_items: number;
  max_items: number;
  item_labels: Labels;
  summary_fields: string[];
  visible_if: VisibleIfDef | null;
  fields: FormFieldDef[];
  groups: FormGroupDef[];
}

export interface FormTemplateDef {
  key: string;
  version: number;
  icon: string;
  title: string;
  description: string;
  titles: Labels;
  descriptions: Labels;
  sections: FormGroupDef[];
}

export type ValueStateName =
  | "filled"
  | "inferred"
  | "approximate"
  | "unknown"
  | "declined"
  | "missing"
  | "conflict";

export interface FormValueEntry {
  value: string | number | boolean | string[] | null;
  state: ValueStateName;
  quote: string | null;
  confidence: number | null;
  manual: boolean;
  updated_at: string;
  alternate: { value: FormValueEntry["value"]; quote: string | null } | null;
}

export interface FormContainer {
  id?: string;
  values: Record<string, FormValueEntry>;
  groups: Record<string, FormNode>;
}

export interface FormRepeatNode {
  items: FormContainer[];
}

export type FormNode = FormContainer | FormRepeatNode;

export interface FormSubmissionSummary {
  submission_id: string;
  workspace_id: string;
  template_key: string;
  template_version: number;
  template_title: string | null;
  template_icon: string | null;
  title: string;
  status: "draft" | "submitted";
  revision: number;
  completion_pct: number;
  issue_count: number;
  created_at: string;
  updated_at: string;
  submitted_at: string | null;
}

export interface FormIssue {
  id: string;
  kind: "conflict" | "rule_error" | "missing" | "missing_items" | "rule_warning";
  level: "error" | "warning";
  message: string;
  path: string | null;
}

export interface FormQuestion {
  issue_id: string;
  kind: FormIssue["kind"];
  prompt: string;
  path: string | null;
  field_type: FormFieldType | null;
  options: { value: string; label: string }[];
}

export interface FormFillRun {
  run_id: string;
  status: "applied" | "no_op" | "clarify" | "failed";
  input_kind: "voice" | "text";
  transcript: string;
  summary: string;
  rejected: string[];
  error_code: string | null;
  error_message: string | null;
  revision_after: number | null;
  created_at: string;
}

export interface FormView {
  success: boolean;
  submission: FormSubmissionSummary;
  template: FormTemplateDef;
  data: Record<string, FormNode>;
  issues: FormIssue[];
  questions: FormQuestion[];
  completion: { answered: number; required: number; percent: number };
  last_run: FormFillRun | null;
  ai_questions: { prompt: string; options: string[]; paths: string[] }[];
}

export type FormEditOp = {
  op_type: "add_item" | "set_value" | "mark_state" | "clear_value" | "remove_item";
  path?: string;
  group_path?: string;
  item_path?: string;
  client_ref?: string;
  value?: string;
  state?: "unknown" | "declined";
};

/** Raw, editable template definition as stored for imported forms. */
export interface RawFieldDef {
  key: string;
  type: FormFieldType;
  label: Labels;
  required?: boolean;
  min?: number;
  max?: number;
  unit?: string;
  sensitive?: boolean;
  visible_if?: VisibleIfDef;
  options?: { code: string; label: Labels }[];
  [extra: string]: unknown;
}

export interface RawGroupDef {
  key: string;
  title: Labels;
  fields: RawFieldDef[];
  groups?: RawGroupDef[];
  repeat?: { min?: number; max?: number; item_label?: Labels };
  [extra: string]: unknown;
}

export interface RawTemplateDef {
  key: string;
  version: number;
  title: Labels;
  description?: Labels;
  sections: RawGroupDef[];
  [extra: string]: unknown;
}

export interface StoredTemplateInfo {
  key: string;
  version: number;
  status: "draft" | "published";
  source: "document" | "xlsform" | "voice" | "manual";
  source_filename: string | null;
  title: string;
  definition: RawTemplateDef;
  notes: string[];
  created_at: string;
  updated_at: string;
  published_at: string | null;
}

export interface WorkspaceTemplateDef extends FormTemplateDef {
  custom?: boolean;
  source?: string;
}
