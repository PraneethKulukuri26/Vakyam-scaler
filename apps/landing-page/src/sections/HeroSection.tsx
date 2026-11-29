import { ArrowRight, UserCheck } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { HeroVoiceTransform } from "../components/illustrations/HeroVoiceTransform";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";

export function HeroSection() {
  return (
    <section className="relative overflow-hidden border-b border-earth-200 bg-earth-50 pt-14 pb-18 sm:pt-20 sm:pb-24">

      <Container className="relative">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12 lg:gap-10">
          <div className="lg:col-span-6">
            <Reveal>
              <Badge tone="indigo" className="mb-5">
                Made for Everyday India
              </Badge>

              <h1 className="text-4xl font-extrabold tracking-tight text-earth-900 sm:text-5xl lg:leading-[1.08]">
                Technology should understand the way you speak.
              </h1>

              <p className="mt-5 max-w-xl text-base leading-relaxed text-earth-500 sm:text-lg">
                From kirana counters and workshops to clinics, farms, and classrooms — speak in
                your own Indian language and turn natural voice into finished work.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
                <Button size="lg" to="/login">
                  Get Started
                  <ArrowRight className="h-4 w-4" />
                </Button>
                <Button size="lg" variant="secondary" href="#use-cases">
                  <UserCheck className="h-4 w-4 text-brand-600" />
                  See Everyday Use Cases
                </Button>
              </div>

              <div className="mt-8 flex flex-col gap-2 border-t border-earth-200 pt-5 text-xs font-medium text-earth-500 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-6">
                <span>10+ Indian languages &amp; dialects</span>
                <span aria-hidden="true" className="hidden text-earth-300 sm:inline">•</span>
                <span>Hands-free while you work</span>
                <span aria-hidden="true" className="hidden text-earth-300 sm:inline">•</span>
                <span>Voice to organized records</span>
              </div>
            </Reveal>
          </div>

          <div className="lg:col-span-6">
            <Reveal delay={0.12}>
              <HeroVoiceTransform />
            </Reveal>
          </div>
        </div>
      </Container>
    </section>
  );
}
