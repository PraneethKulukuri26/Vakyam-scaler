export type UseCaseCategory = "all" | "field" | "commerce" | "teams";

export interface UseCaseItem {
  id: string;
  title: string;
  category: Exclude<UseCaseCategory, "all">;
  description: string;
  exampleVoice: string;
  expectedOutcome: string;
  note?: string;
  accent: "indigo" | "violet" | "slate" | "emerald" | "amber" | "sky" | "rose";
  featured?: boolean;
}

export const USE_CASE_CATEGORIES: { id: UseCaseCategory; label: string }[] = [
  { id: "all", label: "All scenarios" },
  { id: "field", label: "Hands-busy & field" },
  { id: "commerce", label: "Commerce & care" },
  { id: "teams", label: "Learning & teams" },
];

export const USE_CASES: UseCaseItem[] = [
  {
    id: "automotive-workshops",
    title: "Automotive workshops",
    category: "field",
    featured: true,
    accent: "indigo",
    description:
      "Mechanics working under the hood can eventually record customer complaints, service details, repair notes and spare parts requirements using natural speech instead of wiping oil off hands to type.",
    exampleVoice:
      '"Customer reports brake squeal at low speed. Front pads worn, replace pair and top up brake fluid."',
    expectedOutcome: "Job card notes & spare parts summary (illustrative scenario)",
  },
  {
    id: "retail-small-business",
    title: "Retail and small businesses",
    category: "commerce",
    accent: "violet",
    description:
      "Shopkeepers can use voice-enabled billing or ledger apps to dictate customer details, order lists, credit entries and stock updates during busy counter hours.",
    exampleVoice:
      '"Add ten litres milk and two kilos jaggery to Kalyan Store order for Madhapur."',
    expectedOutcome: "Draft order line items ready for review (illustrative scenario)",
  },
  {
    id: "field-operations",
    title: "Field operations",
    category: "field",
    accent: "emerald",
    description:
      "Survey workers visiting homes and communities can capture household information, verification notes and field observations without juggling nested mobile dropdowns.",
    exampleVoice:
      '"Household four verified, clean water tap connected, meter reading two zero four."',
    expectedOutcome: "Survey entry populated cleanly from spoken notes (illustrative scenario)",
  },
  {
    id: "healthcare",
    title: "Healthcare documentation",
    category: "commerce",
    accent: "sky",
    description:
      "Healthcare applications can adopt voice interaction for clinical notes and structured intake documentation, subject to appropriate institutional privacy and regulatory safeguards.",
    exampleVoice:
      '"Follow-up visit for mild fever since two days, blood pressure normal, schedule lab review."',
    expectedOutcome: "Structured intake draft for clinician sign-off (illustrative scenario)",
    note: "Subject to healthcare privacy, consent and regulatory requirements.",
  },
  {
    id: "agriculture",
    title: "Agriculture",
    category: "field",
    accent: "amber",
    description:
      "Agricultural advisory and farm-management tools can let growers log field observations, irrigation schedules, input expenses and seasonal reminders hands-free.",
    exampleVoice:
      '"Applied urea on north paddy plot this morning, inspect leaf spots again on Friday."',
    expectedOutcome: "Crop log activity & reminder item (illustrative scenario)",
  },
  {
    id: "education",
    title: "Education",
    category: "teams",
    accent: "rose",
    description:
      "Educational apps can support spoken classroom reflections, attendance remarks, reading exercises and regional-language communication between teachers and families.",
    exampleVoice:
      '"Grade six science assignment submitted by Ananya, needs extra practice on circuits diagram."',
    expectedOutcome: "Teacher observation & feedback note (illustrative scenario)",
  },
  {
    id: "enterprise-office",
    title: "Enterprise and office applications",
    category: "teams",
    featured: true,
    accent: "slate",
    description:
      "Office teams and SaaS operators can attach voice input to internal reports, meeting follow-ups, incident notes and repetitive back-office documentation forms.",
    exampleVoice:
      '"Client onboarding call completed for Hyderabad branch; send compliance checklist tomorrow."',
    expectedOutcome: "CRM summary & follow-up task draft (illustrative scenario)",
  },
];

export interface ScriptShowcaseItem {
  id: string;
  scriptText: string;
  languageName: string;
  regionLabel: string;
  samplePhrase: string;
}

export const INDIAN_SCRIPTS: ScriptShowcaseItem[] = [
  {
    id: "te",
    scriptText: "తెలుగు",
    languageName: "Telugu",
    regionLabel: "Andhra Pradesh & Telangana",
    samplePhrase: "కొత్త కస్టమర్ వివరాలు నమోదు చేయండి",
  },
  {
    id: "hi",
    scriptText: "हिन्दी",
    languageName: "Hindi",
    regionLabel: "Northern & Central India",
    samplePhrase: "नया ग्राहक विवरण जोड़ें",
  },
  {
    id: "ta",
    scriptText: "தமிழ்",
    languageName: "Tamil",
    regionLabel: "Tamil Nadu & Puducherry",
    samplePhrase: "புதிய வாடிக்கையாளர் விவரத்தை பதிவு செய்",
  },
  {
    id: "kn",
    scriptText: "ಕನ್ನಡ",
    languageName: "Kannada",
    regionLabel: "Karnataka",
    samplePhrase: "ಹೊಸ ಗ್ರಾಹಕರ ವಿವರಗಳನ್ನು ಸೇರಿಸಿ",
  },
  {
    id: "ml",
    scriptText: "മലയാളം",
    languageName: "Malayalam",
    regionLabel: "Kerala",
    samplePhrase: "പുതിയ ഉപഭോക്തൃ വിവരങ്ങൾ ചേർക്കുക",
  },
  {
    id: "mr",
    scriptText: "मराठी",
    languageName: "Marathi",
    regionLabel: "Maharashtra",
    samplePhrase: "नवीन ग्राहकाची नोंद करा",
  },
  {
    id: "bn",
    scriptText: "বাংলা",
    languageName: "Bengali",
    regionLabel: "West Bengal",
    samplePhrase: "নতুন গ্রাহকের তথ্য যোগ করুন",
  },
];
