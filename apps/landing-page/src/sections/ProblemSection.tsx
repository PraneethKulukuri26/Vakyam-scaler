import { Clock, Globe2, Hand, Keyboard, Layers3 } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { SectionHeading } from "../components/ui/SectionHeading";

const CHALLENGES = [
  {
    icon: Keyboard,
    title: "Repetitive typing and data entry",
    description:
      "Staff spend valuable minutes tapping through tiny mobile forms to enter names, notes and updates they could state aloud in seconds.",
  },
  {
    icon: Layers3,
    title: "Complicated application interfaces",
    description:
      "Nested menus, multi-step screens and dense tables force users to adapt to rigid software layouts while serving real customers.",
  },
  {
    icon: Hand,
    title: "Hands-busy working environments",
    description:
      "Mechanics, shopkeepers, clinicians and field workers rarely sit cleanly at a desk keyboard while the work is happening.",
  },
  {
    icon: Globe2,
    title: "Language and script barriers",
    description:
      "English-only typing excludes millions of capable professionals who think, speak and work fluidly in regional Indian languages.",
  },
  {
    icon: Clock,
    title: "Delayed or incomplete records",
    description:
      "When capturing details feels tedious during the job, important observations get postponed until end of day or missed altogether.",
  },
];

export function ProblemSection() {
  return (
    <section id="problem" className="border-b border-earth-200 bg-white py-18 sm:py-24">
      <Container>
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:gap-12">
          <div className="lg:col-span-5">
            <Reveal>
              <SectionHeading
                eyebrow="The Everyday Friction"
                title="Technology should adapt to people. Not the other way around."
                description="Most business software assumes someone has spare hands, an English keyboard and time to navigate complex screens. Natural speech closes that gap."
              />

              <div className="mt-8 overflow-hidden rounded-2xl border border-earth-200 bg-earth-50">
                <div className="aspect-video w-full overflow-hidden">
                  <img
                    src="/images/indian-warli-art.jpg"
                    alt="Traditional Warli folk painting celebrating Indian community rhythm and expression"
                    className="h-full w-full object-cover"
                  />
                </div>
                <div className="p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-brand-900">
                    Voice matches how India works
                  </p>
                  <p className="mt-1 text-sm text-earth-500">
                    Speak naturally in your language instead of stopping work to type.
                  </p>
                </div>
              </div>
            </Reveal>
          </div>

          <div className="lg:col-span-7">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {CHALLENGES.map((item, idx) => {
                const Icon = item.icon;
                return (
                  <Reveal
                    key={item.title}
                    delay={idx * 0.05}
                    className={idx === CHALLENGES.length - 1 ? "sm:col-span-2" : ""}
                  >
                    <div className="h-full rounded-xl border border-earth-200 bg-earth-50/60 p-5 transition-colors hover:border-brand-200 hover:bg-white">
                      <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-earth-200 bg-white text-brand-600">
                        <Icon className="h-4.5 w-4.5" />
                      </span>
                      <h3 className="mt-3.5 text-base font-semibold text-earth-900">
                        {item.title}
                      </h3>
                      <p className="mt-1.5 text-sm leading-relaxed text-earth-500">
                        {item.description}
                      </p>
                    </div>
                  </Reveal>
                );
              })}
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}
