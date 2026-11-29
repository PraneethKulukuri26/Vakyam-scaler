export interface UseCaseDescriptorItem {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
  supports_incremental_updates: boolean;
  intelligence_ready: boolean;
}

export interface WorkspaceListItemEntry {
  item_id: string;
  list_id: string;
  category_id: string;
  name: string;
  original_name: string;
  normalized_name: string;
  description: string | null;
  quantity: string | null;
  unit: string | null;
  checked: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceListCategory {
  category_id: string;
  name: string;
  normalized_name: string;
  sort_order: number;
  items: WorkspaceListItemEntry[];
}

export interface WorkspaceListArtifact {
  list_id: string;
  workspace_id: string;
  title: string;
  title_is_manual: boolean;
  description: string | null;
  status: string;
  revision: number;
  categories: WorkspaceListCategory[];
  created_at: string;
  updated_at: string;
}

export interface InitialListItemInput {
  name: string;
  original_name?: string | null;
  category_name?: string;
  quantity?: string | null;
  unit?: string | null;
  description?: string | null;
  checked?: boolean;
}

export interface RecordingAttemptItem {
  attempt_id: string;
  attempt_number: number;
  status: string;
  mode: string;
  requested_language: string | null;
  detected_language: string | null;
  language_confidence: number | null;
  transcript: string | null;
  provider_name: string | null;
  provider_model: string | null;
  latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface RecordingArtifact {
  recording_id: string;
  workspace_id: string;
  original_filename: string;
  content_type: string | null;
  detected_format: string | null;
  byte_size: number;
  duration_ms: number | null;
  sample_rate_hz: number | null;
  channels: number | null;
  recording_state: string;
  latest_attempt_number: number;
  created_at: string;
  updated_at: string;
}

export interface RecordingUploadResponse {
  success: boolean;
  recording: RecordingArtifact;
  latest_transcription: RecordingAttemptItem | null;
  attempts: RecordingAttemptItem[];
  deferred_transcription_error: { code: string; message: string } | null;
}

export interface RecordingDetailResponse {
  success: boolean;
  recording: RecordingArtifact;
  attempts: RecordingAttemptItem[];
}

export interface ClarificationOptionItem {
  option_id: string;
  label: string;
  description: string | null;
  target_item_id: string | null;
  target_category_id: string | null;
}

export interface ClarificationQuestionItem {
  question_id: string;
  reason: string;
  prompt: string;
  target_phrase: string | null;
  allow_custom_answer: boolean;
  options: ClarificationOptionItem[];
}

export interface ClarificationAnswerInput {
  question_id: string;
  selected_option_id?: string | null;
  answer_text?: string | null;
}

export interface ClarificationRoundRecord {
  round_number: number;
  questions: ClarificationQuestionItem[];
  answers: ClarificationAnswerInput[];
}

export type ProcessingRunStatusValue =
  | "running"
  | "awaiting_clarification"
  | "applied"
  | "no_op"
  | "failed"
  | "not_implemented"
  | "cancelled"
  | "stale"
  | "expired";

export interface ProcessingRunArtifact {
  run_id: string;
  workspace_id: string;
  use_case_id: string;
  status: ProcessingRunStatusValue;
  retry_of_run_id: string | null;
  pinned_recording_id: string;
  pinned_transcription_attempt_id: string;
  pinned_attempt_number: number;
  pinned_recording_name: string;
  pinned_transcript: string;
  pinned_detected_language: string | null;
  pinned_target_list_id: string | null;
  pinned_applied_list_id: string | null;
  pinned_applied_list_title: string | null;
  recording_id: string | null;
  transcription_attempt_id: string | null;
  target_list_id: string | null;
  applied_list_id: string | null;
  base_revision: number | null;
  applied_revision: number | null;
  idempotency_key: string;
  proposed_title: string | null;
  proposed_description: string | null;
  proposed_operations: Record<string, unknown>[];
  summary: string;
  clarification_round: number;
  pending_clarifications: ClarificationQuestionItem[];
  clarification_history: ClarificationRoundRecord[];
  clarification_expires_at: string | null;
  llm_provider: string | null;
  llm_model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  llm_latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  recording_deleted_at: string | null;
  list_deleted_at: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface ProcessingRunResponse {
  success: boolean;
  run: ProcessingRunArtifact;
  applied_list: WorkspaceListArtifact | null;
}

export interface WorkspaceListRevisionItem {
  revision_id: string;
  list_id: string;
  revision_number: number;
  actor_type: string;
  actor_id: string;
  summary: string;
  operations: Record<string, unknown>[];
  snapshot: WorkspaceListArtifact;
  created_at: string;
}
