import { Info } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";
import { INDIAN_LANGUAGE_DEMOS } from "../data/indianLanguages";

export function LanguageSection() {
  const showcased = INDIAN_LANGUAGE_DEMOS.filter((l) => l.id !== "en-in");

  return (
    <section id="languages" className="border-b border-earth-200 bg-white py-18 sm:py-24">
      <Container>
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:items-start">
          <div className="lg:col-span-5">
            <Reveal>
              <SectionHeading
                eyebrow="India-First Accessibility"
                title="Speak in the language you are comfortable with."
                description="India speaks dozens of languages across every district and workplace. Speak naturally in your mother tongue and get clean regional text or translated output effortlessly."
              />

              <div className="mt-6 space-y-3 text-sm leading-relaxed text-earth-500">
                <p>
                  Real conversations across Indian towns mix regional scripts with everyday English
                  words — Vakyam is built for natural speech rather than textbook English typing.
                </p>
              </div>

              <div className="mt-6 rounded-xl border border-brand-200/80 bg-brand-50/40 p-4 text-xs leading-relaxed text-brand-900">
                <div className="flex items-start gap-2.5">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                  <p>
                    Built on Indian multilingual speech processing with native script output and
                    translation support across India&apos;s major spoken languages.
                  </p>
                </div>
              </div>
            </Reveal>
          </div>

          <div className="lg:col-span-7">
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
              {showcased.map((lang, idx) => (
                <Reveal key={lang.id} delay={idx * 0.03}>
                  <div className="flex h-full flex-col justify-between rounded-xl border border-earth-200 bg-earth-50/70 p-4 transition-colors hover:border-brand-200 hover:bg-white">
                    <div>
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="indic-script text-xl font-semibold text-earth-900">
                          {lang.scriptName}
                        </span>
                        <span className="text-xs font-medium text-brand-600">
                          {lang.englishName}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-earth-500">{lang.region}</p>
                    </div>

                    <div className="mt-3 rounded-lg border border-earth-200 bg-white px-3 py-2 text-xs">
                      <p className="indic-script font-medium text-earth-900">
                        &ldquo;{lang.greetingSample}&rdquo;
                      </p>
                      <p className="mt-1 border-t border-earth-100 pt-1 text-[11px] text-earth-500">
                        {lang.greetingTranslation}
                      </p>
                    </div>
                  </div>
                </Reveal>
              ))}

              <Reveal delay={0.3}>
                <div className="flex h-full flex-col justify-between rounded-xl border border-dashed border-haldi-300 bg-haldi-50/35 p-4 sm:col-span-2 lg:col-span-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-earth-900">
                      Conversational code-mixing across every language
                    </h3>
                    <Badge tone="planned">Hinglish · Tenglish · Tanglish</Badge>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-earth-500">
                    Mix your mother tongue naturally with everyday English words without changing
                    how you speak.
                  </p>
                </div>
              </Reveal>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}
