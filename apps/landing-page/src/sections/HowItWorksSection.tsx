import { useState } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { AudioWaveform, CheckCircle2, FileCheck2, Sparkles } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";
import { INDIAN_LANGUAGE_DEMOS } from "../data/indianLanguages";

const STEPS = [
  {
    id: "speak",
    number: "Step 1",
    title: "Speak",
    badge: { text: "Your language", tone: "indigo" as const },
    icon: AudioWaveform,
    description:
      "Speak naturally in Telugu, Hindi, Tamil, Kannada, Marathi, Bengali, or mixed speech instead of filling long forms.",
  },
  {
    id: "process",
    number: "Step 2",
    title: "Transcribe & Translate",
    badge: { text: "Multilingual", tone: "available" as const },
    icon: FileCheck2,
    description:
      "Vakyam processes your regional voice and provides clean native text plus clear translation for every team.",
  },
  {
    id: "use",
    number: "Step 3",
    title: "Use",
    badge: { text: "Ready output", tone: "planned" as const },
    icon: Sparkles,
    description:
      "Names, cities, and daily work items are structured cleanly so everyday tasks finish in seconds.",
  },
] as const;

export function HowItWorksSection() {
  const [activeStep, setActiveStep] = useState<string>("speak");
  const [selectedLangId, setSelectedLangId] = useState<string>("te");
  const prefersReducedMotion = useReducedMotion();
  const current = STEPS.find((s) => s.id === activeStep) ?? STEPS[0];
  const langDemo =
    INDIAN_LANGUAGE_DEMOS.find((item) => item.id === selectedLangId) ?? INDIAN_LANGUAGE_DEMOS[0];

  return (
    <section id="how-it-works" className="border-b border-earth-200 bg-white py-18 sm:py-24">
      <Container>
        <Reveal>
          <SectionHeading
            eyebrow="How It Works"
            title="From spoken Indian languages to clear daily records."
            description="Pick any language below to preview how Vakyam turns everyday speech into readable text, translation, and organized details."
          />
        </Reveal>

        <div className="mt-12 grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
          {/* Interactive Step Selectors */}
          <div className="space-y-3 lg:col-span-5">
            {STEPS.map((step) => {
              const Icon = step.icon;
              const isActive = step.id === activeStep;
              return (
                <button
                  key={step.id}
                  type="button"
                  onClick={() => setActiveStep(step.id)}
                  className={`w-full rounded-xl border p-4 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${
 isActive
                      ? "border-brand-300 bg-brand-50/45 shadow-sm"
                      : "border-earth-200 bg-earth-50/60 hover:border-earth-300 hover:bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2 text-sm font-semibold text-earth-900">
                      <span
                        className={`flex h-7 w-7 items-center justify-center rounded-lg border ${
 isActive
                            ? "border-brand-200 bg-brand-600 text-white"
                            : "border-earth-200 bg-white text-earth-500"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                      <span>
                        {step.number} — {step.title}
                      </span>
                    </span>
                    <Badge tone={step.badge.tone}>{step.badge.text}</Badge>
                  </div>
                  <p className="mt-2.5 pl-9 text-sm leading-relaxed text-earth-500">
                    {step.description}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Multilingual Visual Transformation Stage */}
          <div className="lg:col-span-7">
            <div className="rounded-2xl border border-earth-200 bg-earth-50 p-5 sm:p-7">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-earth-200 pb-4">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-brand-900">
                    Live Multilingual Preview
                  </span>
                  <h3 className="mt-1 text-lg font-bold text-earth-900">
                    {current.number}: {current.title} ({langDemo.englishName})
                  </h3>
                </div>
                <Badge tone={current.badge.tone}>{current.badge.text}</Badge>
              </div>

              <div className="mt-4 flex flex-wrap gap-1.5">
                {INDIAN_LANGUAGE_DEMOS.slice(0, 8).map((item) => {
                  const chosen = item.id === langDemo.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedLangId(item.id)}
                      className={`indic-script rounded-lg border px-2.5 py-1 text-xs font-semibold transition-all ${
 chosen
                          ? "border-brand-600 bg-brand-600 text-white"
                          : "border-earth-200 bg-white text-earth-500 hover:border-brand-200 hover:text-earth-900"
                      }`}
                    >
                      {item.scriptName}
                    </button>
                  );
                })}
              </div>

              <div className="mt-4 space-y-4">
                {/* Spoken in Native Script */}
                <div
                  className={`rounded-xl border p-4 transition-all ${
 activeStep === "speak"
                      ? "border-brand-300 bg-white ring-2 ring-brand-100"
                      : "border-earth-200 bg-white/80"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs font-medium text-earth-500">
                    <span>Spoken in {langDemo.englishName}</span>
                    <span className="indic-script font-semibold text-brand-600">
                      {langDemo.scriptName}
                    </span>
                  </div>
                  <p className="indic-script mt-1.5 text-sm font-semibold text-earth-900">
                    &ldquo;{langDemo.greetingSample}&rdquo;
                  </p>
                </div>

                {/* Translated / Transcribed */}
                <div
                  className={`rounded-xl border p-4 transition-all ${
 activeStep === "process"
                      ? "border-leaf-300 bg-white ring-2 ring-leaf-100"
                      : "border-earth-200 bg-white/80"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-earth-500">
                    <span className="inline-flex items-center gap-1.5 text-leaf-700">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Transcript &amp; Translation
                    </span>
                    <span className="text-[11px] font-medium text-brand-900">
                      {langDemo.englishName} → English
                    </span>
                  </div>
                  <p className="indic-script mt-1.5 text-sm font-medium text-earth-900">
                    {langDemo.greetingSample}
                  </p>
                  <p className="mt-1 text-xs text-earth-500">{langDemo.greetingTranslation}</p>
                </div>

                {/* Structured */}
                <motion.div
                  layout={!prefersReducedMotion}
                  className={`rounded-xl border p-4 transition-all ${
 activeStep === "use"
                      ? "border-haldi-300 bg-white ring-2 ring-haldi-100"
                      : "border-earth-200 bg-white/80"
                  }`}
                >
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-medium text-brand-900">
                      Clean organized output
                    </span>
                    <Badge tone="planned">Bilingual record</Badge>
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className="rounded-lg border border-earth-200 bg-earth-50 px-3 py-2">
                      <span className="block text-[10px] font-semibold uppercase tracking-wider text-earth-500">
                        Customer Name
                      </span>
                      <span className="indic-script mt-0.5 block text-sm font-semibold text-earth-900">
                        {langDemo.customerNative} ({langDemo.customerEnglish})
                      </span>
                    </div>
                    <div className="rounded-lg border border-earth-200 bg-earth-50 px-3 py-2">
                      <span className="block text-[10px] font-semibold uppercase tracking-wider text-earth-500">
                        Location
                      </span>
                      <span className="indic-script mt-0.5 block text-sm font-semibold text-earth-900">
                        {langDemo.cityNative} ({langDemo.cityEnglish})
                      </span>
                    </div>
                  </div>
                </motion.div>
              </div>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}
