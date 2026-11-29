import {
  Blocks,
  BookOpenCheck,
  Compass,
  FileSpreadsheet,
  Languages,
  Wrench,
} from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { SectionHeading } from "../components/ui/SectionHeading";

const ROADMAP_DIRECTIONS = [
  {
    icon: Languages,
    title: "Deeper multilingual voice interaction",
    description:
      "Expanding verified support across Indian languages, everyday accents and natural code-mixed conversation.",
  },
  {
    icon: BookOpenCheck,
    title: "Generalized vocabulary understanding",
    description:
      "Supporting domain terminology, regional place names and product vocabularies cleanly across sectors.",
  },
  {
    icon: FileSpreadsheet,
    title: "Configurable form filling",
    description:
      "Letting applications define target fields so spoken descriptions turn into clean structured drafts.",
  },
  {
    icon: Compass,
    title: "Application-specific context",
    description:
      "Adapting interpretation based on the consuming application's screen, role or business domain.",
  },
  {
    icon: Blocks,
    title: "Reusable workflow integration",
    description:
      "Allowing teams to route voice-derived information straight into existing approval or record-keeping tools.",
  },
  {
    icon: Wrench,
    title: "Fits into everyday tools",
    description:
      "Connecting cleanly with the billing, clinic, workshop, and team tools people already rely on.",
  },
];

export function VisionSection() {
  return (
    <section id="vision" className="border-b border-earth-200 bg-white py-18 sm:py-24">
      <Container>
        <Reveal>
          <SectionHeading
            eyebrow="Product Vision"
            badge={<Badge tone="planned">Long-term product direction</Badge>}
            title="A more natural way to interact with technology."
            description="Vakyam aims to become reusable voice infrastructure for applications across industries—evolving carefully from reliable speech processing toward full workflow enablement."
            align="center"
          />
        </Reveal>

        <div className="mt-12 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {ROADMAP_DIRECTIONS.map((item, idx) => {
            const Icon = item.icon;
            return (
              <Reveal key={item.title} delay={idx * 0.05}>
                <div className="h-full rounded-xl border border-earth-200 bg-earth-50/60 p-5 transition-colors hover:border-haldi-200 hover:bg-white">
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-haldi-200 bg-haldi-50 text-haldi-500">
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                  <h3 className="mt-3.5 text-base font-bold text-earth-900">{item.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-earth-500">
                    {item.description}
                  </p>
                </div>
              </Reveal>
            );
          })}
        </div>
      </Container>
    </section>
  );
}
