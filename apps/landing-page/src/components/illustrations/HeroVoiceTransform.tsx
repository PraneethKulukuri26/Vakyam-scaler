import { useEffect, useState } from "react";
import { ArrowRight, AudioLines, CheckCircle2, Languages, Sparkles } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { INDIAN_LANGUAGE_DEMOS } from "../../data/indianLanguages";
import { VoiceBars } from "./VoiceBars";
import { Badge } from "../ui/Badge";

export function HeroVoiceTransform() {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const prefersReducedMotion = useReducedMotion();

  useEffect(() => {
    if (prefersReducedMotion) return;
    const timer = window.setInterval(() => {
      setSelectedIdx((prev) => (prev + 1) % INDIAN_LANGUAGE_DEMOS.length);
    }, 3400);
    return () => window.clearInterval(timer);
  }, [prefersReducedMotion]);

  const active = INDIAN_LANGUAGE_DEMOS[selectedIdx] ?? INDIAN_LANGUAGE_DEMOS[0];

  return (
    <div className="relative mx-auto w-full max-w-xl">
      <div className="relative overflow-hidden rounded-2xl border border-earth-200 bg-white p-5 sm:p-6">
        {/* Stage 1: Animated Person Speaking GIF + Synchronized Live Voice-to-Text Box */}
        <div className="rounded-xl border border-earth-200 bg-earth-50 p-3.5">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand-900">
              <AudioLines className="h-3.5 w-3.5 text-brand-600" />
              <span>1. Speak naturally at work</span>
            </div>
            <Badge tone="indigo">
              <span className="indic-script">{active.scriptName}</span>
            </Badge>
          </div>

          <div className="grid grid-cols-12 items-center gap-3 rounded-xl border border-brand-100 bg-brand-50 p-2.5">
            <div className="col-span-5 flex flex-col items-center justify-center gap-1.5">
              <img
                src="/images/indian-shopkeeper-real.jpg"
                alt="Indian shopkeeper speaking at the counter"
                className="h-20 w-full rounded-lg object-cover sm:h-24"
              />
              <VoiceBars size="sm" />
            </div>

            <div className="col-span-7 rounded-xl border border-brand-200/80 bg-white p-3 shadow-2xs">
              <span className="inline-block rounded-full bg-brand-50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-brand-600">
                Voice to Text
              </span>

              <AnimatePresence mode="wait">
                <motion.div
                  key={active.id}
                  initial={prefersReducedMotion ? false : { opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
                  transition={{ duration: 0.25 }}
                  className="mt-2"
                >
                  <p className="indic-script truncate text-sm font-bold text-earth-900">
                    {active.customerNative} · {active.cityNative}
                  </p>
                  <p className="mt-0.5 truncate text-xs font-medium text-brand-600">
                    {active.itemsLabel}
                  </p>
                </motion.div>
              </AnimatePresence>

              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-brand-100">
                <motion.div
                  key={`bar-${active.id}`}
                  className="h-full rounded-full bg-brand-600"
                  initial={prefersReducedMotion ? { width: "100%" } : { width: "18%" }}
                  animate={{ width: "100%" }}
                  transition={prefersReducedMotion ? { duration: 0 } : { duration: 3.1, ease: "easeOut" }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Connector */}
        <div className="my-2.5 flex items-center justify-center">
          <div className="flex h-6 w-6 items-center justify-center rounded-full border border-earth-200 bg-white text-brand-600">
            <ArrowRight className="h-3.5 w-3.5 rotate-90" />
          </div>
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={active.id}
            initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0, y: -6 }}
            transition={{ duration: 0.25 }}
          >
            {/* Stage 2: Native Indian Script + Instant Translation */}
            <div className="rounded-xl border border-brand-200/80 bg-brand-50/35 p-3.5">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-brand-900">
                  <Languages className="h-3.5 w-3.5 text-brand-600" />
                  <span>2. {active.englishName} Speech &amp; Translation</span>
                </div>
                <Badge tone="available">
                  <CheckCircle2 className="h-3 w-3" />
                  Understood
                </Badge>
              </div>

              <p className="indic-script text-sm font-semibold leading-relaxed text-earth-900">
                &ldquo;{active.spokenText}&rdquo;
              </p>
              <p className="mt-1.5 border-t border-brand-200/60 pt-1.5 text-xs text-brand-900">
                <span className="font-semibold">Translated:</span> {active.translatedText}
              </p>
            </div>

            {/* Connector */}
            <div className="my-2.5 flex items-center justify-center">
              <div className="flex h-6 w-6 items-center justify-center rounded-full border border-earth-200 bg-white text-haldi-500">
                <ArrowRight className="h-3.5 w-3.5 rotate-90" />
              </div>
            </div>

            {/* Stage 3: Ready Work Entry (Native + English) */}
            <div className="rounded-xl border border-haldi-200/90 bg-haldi-50 p-3.5">
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-brand-900">
                  <Sparkles className="h-3.5 w-3.5 text-haldi-500" />
                  <span>3. Ready work entry</span>
                </div>
                <Badge tone="planned">Easier than typing</Badge>
              </div>

              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded-lg border border-earth-200 bg-white px-3 py-2">
                  <span className="block text-[10px] font-medium uppercase tracking-wider text-earth-500">
                    Account &amp; City
                  </span>
                  <span className="indic-script mt-0.5 block font-semibold text-earth-900">
                    {active.customerNative} · {active.cityNative}
                  </span>
                  <span className="text-[11px] text-earth-500">
                    {active.customerEnglish} · {active.cityEnglish}
                  </span>
                </div>
                <div className="rounded-lg border border-earth-200 bg-white px-3 py-2">
                  <span className="block text-[10px] font-medium uppercase tracking-wider text-earth-500">
                    Details Captured
                  </span>
                  <span className="mt-0.5 block font-semibold text-earth-900">
                    {active.itemsLabel}
                  </span>
                  <span className="text-[11px] text-brand-600">{active.englishName} mode</span>
                </div>
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
