import { useState } from "react";
import { ArrowRight, Check, Code2, Copy, Plug, Settings2, Terminal } from "lucide-react";
import { Reveal } from "../components/animations/Reveal";
import { Container } from "../components/layout/Container";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { SectionHeading } from "../components/ui/SectionHeading";

const DEV_STEPS = [
  {
    number: "01",
    icon: Plug,
    title: "Connect your application",
    description:
      "Send spoken audio files cleanly over HTTP from your existing web, mobile or back-office product.",
  },
  {
    number: "02",
    icon: Settings2,
    title: "Configure the voice experience",
    description:
      "Choose language hints, mode and optional segments today—with configurable extraction schemas planned next.",
  },
  {
    number: "03",
    icon: Terminal,
    title: "Receive processed voice data",
    description:
      "Consume predictable JSON containing canonical transcripts and audio metadata ready for your UI.",
  },
];

const CURL_SNIPPET = `curl -X POST https://<your-vakyam-host>/api/v1/transcriptions \\
  -H "Authorization: Bearer <API_KEY>" \\
  -F "file=@sample.wav;type=audio/wav" \\
  -F "language=te" \\
  -F "mode=transcribe" \\
  -F "include_segments=true"`;

const JSON_RESPONSE = `{
  "success": true,
  "data": {
    "transcription_id": "tr_8f92c1e...",
    "transcript": "Register a new customer named Ravi from Vijayawada.",
    "detected_language": "te-IN",
    "provider_name": "sarvam",
    "provider_latency_ms": 215
  }
}`;

export function DeveloperSection() {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(CURL_SNIPPET);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section id="developers" className="border-b border-earth-200 bg-earth-50 py-18 sm:py-24">
      <Container>
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:items-start">
          <div className="lg:col-span-5">
            <Reveal>
              <SectionHeading
                eyebrow="For Developers"
                title="Bring voice into the applications you already build."
                description="Vakyam is designed to make voice integration easier for developers by providing reusable speech-processing capabilities through a consistent interface."
              />

              <div className="mt-8 space-y-4">
                {DEV_STEPS.map((step) => {
                  const Icon = step.icon;
                  return (
                    <div
                      key={step.number}
                      className="flex items-start gap-3.5 rounded-xl border border-earth-200 bg-white p-4"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 border border-brand-100">
                        <Icon className="h-4.5 w-4.5" />
                      </span>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-haldi-500">
                            {step.number}
                          </span>
                          <h3 className="text-sm font-bold text-earth-900">{step.title}</h3>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-earth-500">
                          {step.description}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="mt-7 flex flex-wrap items-center gap-3">
                <Button to="/docs" size="lg">
                  <Code2 className="h-4 w-4" />
                  Explore Developer Integration
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </Reveal>
          </div>

          <div className="lg:col-span-7">
            <Reveal delay={0.1}>
              <div className="overflow-hidden rounded-2xl border border-earth-200 bg-white ">
                {/* Code Panel Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-earth-200 bg-earth-50 px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Badge tone="available">Current HTTP REST API</Badge>
                    <span className="font-mono text-xs text-earth-500">
                      POST /api/v1/transcriptions
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={handleCopy}
                    className="inline-flex items-center gap-1.5 rounded-md border border-earth-200 bg-white px-2.5 py-1 text-xs font-medium text-earth-500 hover:border-brand-200 hover:text-earth-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                  >
                    {copied ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-leaf-600" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        Copy curl
                      </>
                    )}
                  </button>
                </div>

                {/* Request Block */}
                <div className="border-b border-earth-200 bg-earth-900 p-4 sm:p-5">
                  <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-earth-200">
                    <code>{CURL_SNIPPET}</code>
                  </pre>
                </div>

                {/* Response Preview */}
                <div className="p-4 sm:p-5">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-earth-500">
                      Canonical JSON Response
                    </span>
                    <span className="text-[11px] font-medium text-leaf-700">200 OK</span>
                  </div>
                  <pre className="overflow-x-auto rounded-xl border border-earth-200 bg-earth-50 p-3.5 font-mono text-xs leading-relaxed text-earth-900">
                    <code>{JSON_RESPONSE}</code>
                  </pre>

                  {/* Planned Schema Vision Note */}
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-haldi-200/80 bg-haldi-50/40 px-3.5 py-2.5 text-xs text-brand-900">
                    <span>
                      Configurable form-extraction rules and workflow webhooks are in future
                      development.
                    </span>
                    <Badge tone="planned">Planned capability</Badge>
                  </div>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </Container>
    </section>
  );
}
