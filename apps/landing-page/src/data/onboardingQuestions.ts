import type {
  EnvironmentId,
  LanguageCode,
  OutputGoalId,
  PlaceholderRecordItem,
  SpeakingStyleId,
  WorkDomainId,
} from "../types/auth";

export const LANGUAGE_OPTIONS: {
  id: LanguageCode;
  label: string;
  nativeLabel: string;
}[] = [
  { id: "te", label: "Telugu", nativeLabel: "తెలుగు" },
  { id: "hi", label: "Hindi", nativeLabel: "हिन्दी" },
  { id: "ta", label: "Tamil", nativeLabel: "தமிழ்" },
  { id: "kn", label: "Kannada", nativeLabel: "ಕನ್ನಡ" },
  { id: "ml", label: "Malayalam", nativeLabel: "മലയാളം" },
  { id: "mr", label: "Marathi", nativeLabel: "मराठी" },
  { id: "bn", label: "Bengali", nativeLabel: "বাংলা" },
  { id: "en", label: "English", nativeLabel: "English" },
  { id: "other", label: "Other regional", nativeLabel: "Regional" },
];

export const SPEAKING_STYLE_OPTIONS: {
  id: SpeakingStyleId;
  label: string;
  hint: string;
}[] = [
  {
    id: "everyday_codemix",
    label: "Mix regional language + English",
    hint: "Everyday conversational speech with English technical or business terms.",
  },
  {
    id: "mostly_regional",
    label: "Mostly regional language",
    hint: "Primarily native regional vocabulary and phrasing.",
  },
  {
    id: "mostly_english",
    label: "Mostly English",
    hint: "Indian English or standard workplace English.",
  },
];

export const WORK_DOMAIN_OPTIONS: {
  id: WorkDomainId;
  label: string;
  description: string;
}[] = [
  {
    id: "retail_shop",
    label: "Retail & small business",
    description: "Orders, counter billing, customer details and stock logs.",
  },
  {
    id: "automotive_workshop",
    label: "Automotive workshop",
    description: "Service complaints, vehicle check-ins and spare parts notes.",
  },
  {
    id: "field_operations",
    label: "Field operations & surveys",
    description: "Household visits, inspections and mobile field reporting.",
  },
  {
    id: "healthcare",
    label: "Healthcare & clinics",
    description: "Clinical intake notes and appointment documentation.",
  },
  {
    id: "agriculture",
    label: "Agriculture & farm logs",
    description: "Crop activities, weather notes and expense tracking.",
  },
  {
    id: "education",
    label: "Education & teaching",
    description: "Classroom feedback, attendance notes and study logs.",
  },
  {
    id: "office_enterprise",
    label: "Office & team operations",
    description: "Meeting follow-ups, daily reports and internal workflows.",
  },
  {
    id: "developer_saas",
    label: "Building an application / SaaS",
    description: "Integrating voice features into software for other users.",
  },
];

export const OUTPUT_GOAL_OPTIONS: {
  id: OutputGoalId;
  label: string;
  hint: string;
}[] = [
  {
    id: "clean_notes",
    label: "Clean readable notes",
    hint: "Accurate text summaries I can read, copy or share quickly.",
  },
  {
    id: "structured_forms",
    label: "Pre-filled form fields",
    hint: "Turning spoken details into names, dates, items and locations.",
  },
  {
    id: "quick_reminders",
    label: "Action items & reminders",
    hint: "Short checklists and follow-ups captured on the go.",
  },
  {
    id: "team_updates",
    label: "Customer & team records",
    hint: "Consistent logs connected to daily business workflows.",
  },
];

export const ENVIRONMENT_OPTIONS: {
  id: EnvironmentId;
  label: string;
}[] = [
  { id: "shop_floor_counter", label: "Shop counter / workshop floor" },
  { id: "outdoor_field", label: "Outdoors / field visits" },
  { id: "quiet_indoor", label: "Quiet desk / clinic / classroom" },
  { id: "on_the_move", label: "On the move / phone hand-held" },
];

export function getLanguageDisplay(code: LanguageCode): string {
  const found = LANGUAGE_OPTIONS.find((l) => l.id === code);
  return found ? `${found.label} (${found.nativeLabel})` : code;
}

export function getWorkDomainLabel(domain: WorkDomainId): string {
  return WORK_DOMAIN_OPTIONS.find((d) => d.id === domain)?.label ?? domain;
}

export function buildTemptingPlaceholderRecords(
  domain: WorkDomainId,
  primaryLanguage: LanguageCode,
): PlaceholderRecordItem[] {
  const langLabel = getLanguageDisplay(primaryLanguage);

  const byDomain: Record<WorkDomainId, PlaceholderRecordItem[]> = {
    automotive_workshop: [
      {
        id: "preview-1",
        title: "Customer Service Job Card",
        domainLabel: "Automotive workshop",
        languageLabel: langLabel,
        sampleSpoken:
          '"Customer Ravi reports brake squeal on front wheel, replace pad set and check fluid."',
        previewSummary: "Captured while inspecting bay 02 — ready for quick review.",
        fields: [
          { label: "Customer", value: "Ravi" },
          { label: "Service", value: "Front brake pad replacement" },
        ],
        timestampLabel: "Sample preview",
      },
      {
        id: "preview-2",
        title: "Spare Parts Reorder Note",
        domainLabel: "Automotive workshop",
        languageLabel: langLabel,
        sampleSpoken: '"Order four oil filters and two clutch cables for afternoon delivery."',
        previewSummary: "Structured parts list preserved alongside audio timestamp.",
        fields: [
          { label: "Items", value: "4x Oil filter, 2x Clutch cable" },
          { label: "Priority", value: "Afternoon batch" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    retail_shop: [
      {
        id: "preview-1",
        title: "Counter Order Entry",
        domainLabel: "Retail & small business",
        languageLabel: langLabel,
        sampleSpoken: '"Add five kg basmati rice and two litres groundnut oil for Suresh."',
        previewSummary: "Voice note converted cleanly into draft order items.",
        fields: [
          { label: "Customer", value: "Suresh" },
          { label: "Items", value: "5kg Rice, 2L Oil" },
        ],
        timestampLabel: "Sample preview",
      },
      {
        id: "preview-2",
        title: "New Customer Ledger Profile",
        domainLabel: "Retail & small business",
        languageLabel: langLabel,
        sampleSpoken: '"Register customer Priya from Benz Circle, number 9876543210."',
        previewSummary: "Saved without typing across mobile screens.",
        fields: [
          { label: "Name", value: "Priya" },
          { label: "Location", value: "Benz Circle" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    field_operations: [
      {
        id: "preview-1",
        title: "Household Verification Log",
        domainLabel: "Field operations",
        languageLabel: langLabel,
        sampleSpoken: '"House twelve verified, tap connection active, meter reading two zero four."',
        previewSummary: "Field observation stored cleanly for daily sync.",
        fields: [
          { label: "Unit", value: "House #12" },
          { label: "Meter", value: "204 (Active)" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    healthcare: [
      {
        id: "preview-1",
        title: "Follow-Up Intake Draft",
        domainLabel: "Healthcare documentation",
        languageLabel: langLabel,
        sampleSpoken: '"Patient reports mild fever since two days, review vitals tomorrow."',
        previewSummary: "Draft clinical summary prepared for practitioner review.",
        fields: [
          { label: "Symptom", value: "Mild fever (2 days)" },
          { label: "Next Step", value: "Vitals review" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    agriculture: [
      {
        id: "preview-1",
        title: "Plot Activity Log",
        domainLabel: "Agriculture",
        languageLabel: langLabel,
        sampleSpoken: '"Completed morning irrigation on north plot, check leaf spots Friday."',
        previewSummary: "Hands-free seasonal log captured from the field.",
        fields: [
          { label: "Plot", value: "North Paddy Plot" },
          { label: "Reminder", value: "Inspect Friday" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    education: [
      {
        id: "preview-1",
        title: "Student Feedback Note",
        domainLabel: "Education",
        languageLabel: langLabel,
        sampleSpoken: '"Grade six lab notebook submitted by Ananya, good progress on circuits."',
        previewSummary: "Spoken observation ready for term records.",
        fields: [
          { label: "Student", value: "Ananya" },
          { label: "Topic", value: "Science · Circuits" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    office_enterprise: [
      {
        id: "preview-1",
        title: "Regional Call Summary",
        domainLabel: "Office & teams",
        languageLabel: langLabel,
        sampleSpoken: '"Onboarding call finished for Vijayawada branch, send checklist today."',
        previewSummary: "Quick voice update captured right after the call.",
        fields: [
          { label: "Branch", value: "Vijayawada" },
          { label: "Action", value: "Send checklist" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
    developer_saas: [
      {
        id: "preview-1",
        title: "API Voice Payload Sample",
        domainLabel: "Developer integration",
        languageLabel: langLabel,
        sampleSpoken: '"Register a new customer named Ravi from Vijayawada."',
        previewSummary: "Canonical voice record returned with metadata and context tags.",
        fields: [
          { label: "Mode", value: "transcribe" },
          { label: "Status", value: "Canonical preview" },
        ],
        timestampLabel: "Sample preview",
      },
    ],
  };

  return byDomain[domain] ?? byDomain.office_enterprise;
}
