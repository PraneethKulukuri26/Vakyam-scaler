import { useState } from "react";
import { Reveal } from "../components/animations/Reveal";
import { UseCaseVisual } from "../components/illustrations/UseCaseVisuals";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";
import { USE_CASE_CATEGORIES, USE_CASES, type UseCaseCategory } from "../data/useCases";

export function UseCasesSection() {
  const [selectedCategory, setSelectedCategory] = useState<UseCaseCategory>("all");

  const visibleCases =
    selectedCategory === "all"
      ? USE_CASES
      : USE_CASES.filter((item) => item.category === selectedCategory);

  return (
    <section id="use-cases" className="border-b border-earth-200 bg-earth-50 py-18 sm:py-24">
      <Container>
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <Reveal>
            <SectionHeading
              eyebrow="Real-World Scenarios"
              badge={<Badge tone="neutral">Illustrative application scenarios</Badge>}
              title="Designed around the way people actually work."
              description="Examples of how different industries and applications can integrate Vakyam as voice workflows mature—rather than dedicated standalone vertical products."
            />
          </Reveal>

          <div
            className="flex flex-wrap gap-2"
            role="tablist"
            aria-label="Filter use cases by work context"
          >
            {USE_CASE_CATEGORIES.map((category) => {
              const active = category.id === selectedCategory;
              return (
                <button
                  key={category.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setSelectedCategory(category.id)}
                  className={`rounded-lg border px-3.5 py-2 text-xs font-semibold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${
 active
                      ? "border-brand-600 bg-brand-600 text-white shadow-sm"
                      : "border-earth-200 bg-white text-earth-500 hover:border-brand-200 hover:text-earth-900"
                  }`}
                >
                  {category.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {visibleCases.map((item, idx) => {
            const spanWide = selectedCategory === "all" && item.id === "enterprise-office";
            return (
              <Reveal
                key={item.id}
                delay={Math.min(idx * 0.05, 0.25)}
                className={spanWide ? "md:col-span-2 lg:col-span-3" : ""}
              >
                <article
                  className={`flex h-full flex-col justify-between rounded-2xl border border-earth-200 bg-white p-5 transition-all hover:border-brand-200 hover: ${
 spanWide ? "lg:grid lg:grid-cols-12 lg:items-center lg:gap-6" : ""
                  }`}
                >
                  <div className={spanWide ? "lg:col-span-5" : ""}>
                    <UseCaseVisual id={item.id} />
                  </div>

                  <div className={spanWide ? "mt-5 lg:mt-0 lg:col-span-7" : "mt-5 flex-1"}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-lg font-bold text-earth-900">{item.title}</h3>
                    </div>

                    <p className="mt-2 text-sm leading-relaxed text-earth-500">
                      {item.description}
                    </p>

                    <div className="mt-4 rounded-xl border border-earth-200 bg-earth-50 p-3 text-xs">
                      <span className="block font-semibold uppercase tracking-wider text-brand-900 text-[10px]">
                        Example spoken input
                      </span>
                      <p className="mt-1 font-medium text-earth-900">{item.exampleVoice}</p>
                      <p className="mt-1.5 text-earth-500">
                        <span className="font-semibold text-brand-600">Outcome:</span>{" "}
                        {item.expectedOutcome}
                      </p>
                      {item.note && (
                        <p className="mt-1.5 border-t border-earth-200 pt-1.5 text-[11px] text-earth-500">
                          {item.note}
                        </p>
                      )}
                    </div>
                  </div>
                </article>
              </Reveal>
            );
          })}
        </div>
      </Container>
    </section>
  );
}
