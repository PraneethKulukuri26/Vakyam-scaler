import { BrainCircuit, Mic, Workflow } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";

const CAPABILITIES = [
  {
    step: "01",
    name: "Capture",
    status: "Available in Voice Engine",
    statusTone: "available" as const,
    icon: Mic,
    summary: "Accept natural spoken input from users across consuming applications.",
    detail:
      "Applications accept spoken audio clips safely across common formats with predictable limits and clear validation.",
    visualLabel: "Audio ingestion & validation",
  },
  {
    step: "02",
    name: "Understand",
    status: "Core active · Context planned",
    statusTone: "indigo" as const,
    icon: BrainCircuit,
    summary: "Process speech and transform spoken words into accurate, usable information.",
    detail:
      "Converts speech into canonical text today, while expanding toward vocabulary hints and application-aware context understanding.",
    visualLabel: "Transcription & language processing",
  },
  {
    step: "03",
    name: "Enable",
    status: "Planned capability",
    statusTone: "planned" as const,
    icon: Workflow,
    summary:
      "Allow consuming applications to turn voice-derived information into structured actions.",
    detail:
      "Future capabilities will let applications configure field schemas and trigger their own form population or business workflows.",
    visualLabel: "Structured fields & workflows",
  },
];

export function PlatformSection() {
  return (
    <section id="platform" className="border-b border-earth-200 bg-earth-50 py-18 sm:py-24">
      <Container>
        <Reveal>
          <SectionHeading
            eyebrow="What Is Vakyam?"
            title="One voice platform. Multiple possibilities."
            description="Vakyam is a generalized voice interaction platform designed to help applications accept natural spoken input and transform it into useful information and, eventually, application-specific actions."
            align="center"
          />
        </Reveal>

        <div className="mt-12 grid grid-cols-1 gap-6 lg:grid-cols-3">
          {CAPABILITIES.map((cap, idx) => {
            const Icon = cap.icon;
            return (
              <Reveal key={cap.name} delay={idx * 0.08}>
                <article className="flex h-full flex-col justify-between rounded-2xl border border-earth-200 bg-white p-6 transition-all hover:border-brand-200">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600 border border-brand-100">
                        <Icon className="h-5 w-5" />
                      </span>
                      <Badge tone={cap.statusTone}>{cap.status}</Badge>
                    </div>

                    <div className="mt-5 flex items-baseline gap-2">
                      <span className="font-mono text-xs font-semibold text-haldi-500">
                        {cap.step}
                      </span>
                      <h3 className="text-xl font-bold text-earth-900">{cap.name}</h3>
                    </div>

                    <p className="mt-2.5 text-sm font-medium leading-relaxed text-earth-900">
                      {cap.summary}
                    </p>
                    <p className="mt-2 text-sm leading-relaxed text-earth-500">{cap.detail}</p>
                  </div>

                  <div className="mt-6 rounded-xl border border-earth-200 bg-earth-50 px-3.5 py-2.5 text-xs font-medium text-earth-500">
                    Layer focus: <span className="text-brand-900">{cap.visualLabel}</span>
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
