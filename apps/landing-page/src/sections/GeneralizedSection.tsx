import { Check } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { GeneralizedHubDiagram } from "../components/illustrations/GeneralizedHubDiagram";
import { Container } from "../components/layout/Container";
import { SectionHeading } from "../components/ui/SectionHeading";

const PLATFORM_TRAITS = [
  "Reusable voice capabilities shared across teams",
  "Application-independent platform design",
  "Configurable application context as workflows expand",
  "Extensible processing capabilities without rewriting pipelines",
  "Supports diverse industries from a single foundation",
  "Replaceable underlying speech-processing providers",
];

export function GeneralizedSection() {
  return (
    <section className="border-b border-earth-200 bg-white py-18 sm:py-24">
      <Container>
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <Reveal>
              <SectionHeading
                eyebrow="Generalized Platform"
                title="Not built for one industry. Designed for many."
                description="Different industries have different requirements. Building a separate voice-processing system for every application creates unnecessary complexity. Vakyam is designed as a reusable platform that applications can adapt to their own requirements."
              />

              <ul className="mt-7 space-y-2.5">
                {PLATFORM_TRAITS.map((trait) => (
                  <li key={trait} className="flex items-start gap-2.5 text-sm text-earth-900">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600">
                      <Check className="h-3.5 w-3.5" />
                    </span>
                    <span>{trait}</span>
                  </li>
                ))}
              </ul>
            </Reveal>
          </div>

          <div className="lg:col-span-7">
            <Reveal delay={0.1}>
              <GeneralizedHubDiagram />
            </Reveal>
          </div>
        </div>
      </Container>
    </section>
  );
}
