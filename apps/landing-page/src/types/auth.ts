export type LanguageCode =
  | "te"
  | "hi"
  | "ta"
  | "kn"
  | "ml"
  | "mr"
  | "bn"
  | "en"
  | "other";

export type WorkDomainId =
  | "automotive_workshop"
  | "retail_shop"
  | "field_operations"
  | "healthcare"
  | "agriculture"
  | "education"
  | "office_enterprise"
  | "developer_saas";

export type SpeakingStyleId =
  | "everyday_codemix"
  | "mostly_regional"
  | "mostly_english";

export type OutputGoalId =
  | "clean_notes"
  | "structured_forms"
  | "quick_reminders"
  | "team_updates";

export type EnvironmentId =
  | "shop_floor_counter"
  | "outdoor_field"
  | "quiet_indoor"
  | "on_the_move";

/**
 * Structured generalized voice preference dictionary collected after login
 * so downstream Vakyam modules can adapt language, context, and workflows.
 */
export interface VoiceProfileDictionary {
  primary_language: LanguageCode;
  secondary_languages: LanguageCode[];
  speaking_style: SpeakingStyleId;
  work_domain: WorkDomainId;
  preferred_output_goal: OutputGoalId;
  speaking_environments: EnvironmentId[];
  frequent_terms: string[];
  updated_at: string;
}

export interface UserAccount {
  id: string;
  identifier: string; // normalized email or phone
  display_name: string;
  created_at: string;
  updated_at: string;
  onboarding_completed: boolean;
  dictionary: VoiceProfileDictionary | null;
}

export interface VoiceRecordItem {
  id: string;
  title: string;
  language: string;
  transcript: string;
  duration_ms: number | null;
  created_at: string;
}

export interface PlaceholderRecordItem {
  id: string;
  title: string;
  domainLabel: string;
  languageLabel: string;
  sampleSpoken: string;
  previewSummary: string;
  fields: { label: string; value: string }[];
  timestampLabel: string;
}

export interface WorkspaceItem {
  id: string;
  name: string;
  purpose: string | null;
  created_at: string;
  updated_at: string;
}
