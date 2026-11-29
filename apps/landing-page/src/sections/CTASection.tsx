import { ArrowRight, Mic } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Button } from "../components/ui/Button";

export function CTASection() {
  return (
    <section className="bg-earth-50 py-18 sm:py-24">
      <Container>
        <Reveal>
          <div className="relative overflow-hidden rounded-3xl border border-brand-800 bg-brand-700 px-6 py-12 text-center text-white sm:px-12 sm:py-16">
            <div className="relative mx-auto max-w-2xl">
              <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
                Let&apos;s make technology easier to talk to.
              </h2>
              <p className="mt-4 text-base leading-relaxed text-brand-100 sm:text-lg">
                Whether you run a workshop, manage customer visits, teach a class, or keep daily
                team notes, Vakyam adapts to the way you naturally speak.
              </p>

              <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row">
                <Button
                  size="lg"
                  to="/login"
                  className="bg-white !text-brand-900 hover:bg-brand-50 shadow-sm"
                >
                  <Mic className="h-4 w-4" />
                  Get Started Free
                </Button>
                <Button
                  size="lg"
                  href="#platform"
                  className="border border-white/25 bg-white/10 !text-white hover:bg-white/20"
                >
                  Explore Vakyam
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </div>
        </Reveal>
      </Container>
    </section>
  );
}
