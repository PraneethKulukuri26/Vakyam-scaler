import { useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { CheckCircle2, FileText, GitBranch, TableProperties } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";

type DemoMode = "transcription" | "form" | "workflow";

const SAMPLE_SPOKEN_TEXT =
  "Add a new customer named Ravi, phone number 9876543210, from Vijayawada.";

const TABS: {
  id: DemoMode;
  label: string;
  icon: typeof FileText;
  statusText: string;
  statusTone: "available" | "planned";
  summary: string;
}[] = [
  {
    id: "transcription",
    label: "Normal transcription",
    icon: FileText,
    statusText: "Available now",
    statusTone: "available",
    summary: "Spoken audio is converted cleanly into canonical text.",
  },
  {
    id: "form",
    label: "Form filling",
    icon: TableProperties,
    statusText: "Planned capability",
    statusTone: "planned",
    summary:
      "Voice input will eventually be mapped into application-configured form fields.",
  },
  {
    id: "workflow",
    label: "Custom workflows",
    icon: GitBranch,
    statusText: "Planned capability",
    statusTone: "planned",
    summary:
      "Applications will eventually configure voice-derived data to drive custom business actions.",
  },
];

export function DynamicSection() {
  const [mode, setMode] = useState<DemoMode>("transcription");
  const prefersReducedMotion = useReducedMotion();
  const activeTab = TABS.find((t) => t.id === mode) ?? TABS[0];

  return (
    <section className="border-b border-earth-200 bg-earth-50 py-18 sm:py-24">
      <Container>
        <Reveal>
          <SectionHeading
            eyebrow="Dynamic & Adaptable"
            title="Your application. Your context. Your voice experience."
            description="The same spoken sentence can serve simple dictation today or feed structured forms and tailored application workflows as Vakyam evolves."
            align="center"
          />
        </Reveal>

        <div className="mx-auto mt-10 max-w-4xl rounded-2xl border border-earth-200 bg-white p-5 sm:p-8">
          {/* Shared Input Bar */}
          <div className="rounded-xl border border-earth-200 bg-earth-50 p-4">
            <span className="block text-[11px] font-semibold uppercase tracking-wider text-brand-900">
              Same spoken input
            </span>
            <p className="mt-1.5 text-sm font-medium text-earth-900 sm:text-base">
              &ldquo;{SAMPLE_SPOKEN_TEXT}&rdquo;
            </p>
          </div>

          {/* Interactive Tabs */}
          <div
            className="mt-5 grid grid-cols-1 gap-2 rounded-xl bg-earth-100/80 p-1.5 sm:grid-cols-3"
            role="tablist"
            aria-label="Voice configuration modes"
          >
            {TABS.map((tab) => {
              const Icon = tab.icon;
              const selected = tab.id === mode;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setMode(tab.id)}
                  className={`flex items-center justify-center gap-2 rounded-lg px-3.5 py-2.5 text-xs font-semibold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 sm:text-sm ${
 selected
                      ? "bg-white text-earth-900 shadow-sm"
                      : "text-earth-500 hover:text-earth-900"
                  }`}
                >
                  <Icon className={`h-4 w-4 ${selected ? "text-brand-600" : ""}`} />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>

          {/* Output Panel */}
          <motion.div
            key={mode}
            initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.22 }}
            role="tabpanel"
            className="mt-5 rounded-xl border border-earth-200 bg-earth-50 p-5"
          >
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-earth-200 pb-3">
              <p className="text-sm font-medium text-earth-500">{activeTab.summary}</p>
              <Badge tone={activeTab.statusTone}>
                {activeTab.statusTone === "available" && <CheckCircle2 className="h-3 w-3" />}
                {activeTab.statusText}
              </Badge>
            </div>

            {mode === "transcription" && (
              <div className="rounded-lg border border-leaf-200 bg-white p-4">
                <span className="block font-mono text-[11px] text-leaf-700">
                  canonical_transcript
                </span>
                <p className="mt-1.5 text-sm font-medium text-earth-900">
                  {SAMPLE_SPOKEN_TEXT}
                </p>
              </div>
            )}

            {mode === "form" && (
              <div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[11px] font-semibold uppercase tracking-wider text-earth-500">
                      Name
                    </span>
                    <span className="mt-1 block text-sm font-semibold text-earth-900">Ravi</span>
                  </div>
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[11px] font-semibold uppercase tracking-wider text-earth-500">
                      Phone
                    </span>
                    <span className="mt-1 block font-mono text-sm font-semibold text-earth-900">
                      9876543210
                    </span>
                  </div>
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[11px] font-semibold uppercase tracking-wider text-earth-500">
                      Location
                    </span>
                    <span className="mt-1 block text-sm font-semibold text-earth-900">
                      Vijayawada
                    </span>
                  </div>
                </div>
                <p className="mt-3 text-xs text-earth-500">
                  Illustrative future schema extraction — form field mapping is planned and not
                  active in the current Voice Engine.
                </p>
              </div>
            )}

            {mode === "workflow" && (
              <div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-haldi-500">
                      1. Prepare Record
                    </span>
                    <p className="mt-1 text-xs font-medium text-earth-900">
                      Customer: Ravi (+91 9876543210)
                    </p>
                  </div>
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-haldi-500">
                      2. Assign Territory
                    </span>
                    <p className="mt-1 text-xs font-medium text-earth-900">
                      Region Tag: Vijayawada Desk
                    </p>
                  </div>
                  <div className="rounded-lg border border-haldi-200/80 bg-white p-3.5">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-haldi-500">
                      3. Queue Registration
                    </span>
                    <p className="mt-1 text-xs font-medium text-earth-900">
                      Send draft to customer onboarding UI
                    </p>
                  </div>
                </div>
                <p className="mt-3 text-xs text-earth-500">
                  Illustrative customer-registration workflow — automated workflow execution is a
                  planned capability.
                </p>
              </div>
            )}
          </motion.div>
        </div>
      </Container>
    </section>
  );
}
