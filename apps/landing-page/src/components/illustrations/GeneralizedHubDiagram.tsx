import {
  Briefcase,
  ClipboardCheck,
  GraduationCap,
  HeartPulse,
  Layers,
  ShoppingBag,
  Wrench,
} from "lucide-react";

const SPOKES = [
  { label: "Retail & Billing Apps", icon: ShoppingBag, tag: "Orders & ledger" },
  { label: "Workshop Service Tools", icon: Wrench, tag: "Job cards" },
  { label: "Field Survey Portals", icon: ClipboardCheck, tag: "Community intake" },
  { label: "Healthcare Documentation", icon: HeartPulse, tag: "Clinical notes" },
  { label: "Education Platforms", icon: GraduationCap, tag: "Classroom records" },
  { label: "Enterprise SaaS Forms", icon: Briefcase, tag: "CRM & ops" },
];

export function GeneralizedHubDiagram() {
  return (
    <div className="rounded-2xl border border-earth-200 bg-white p-5 sm:p-8 ">
      <div className="flex flex-col items-center gap-6">
        {/* Top Hub */}
        <div className="w-full max-w-md rounded-xl border border-brand-200 bg-brand-700 p-4 text-white shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-white/15">
                <Layers className="h-4.5 w-4.5 text-white" />
              </span>
              <div>
                <p className="text-sm font-semibold tracking-tight">Vakyam Voice Platform</p>
                <p className="text-xs text-brand-100">
                  Shared interface · Configurable context · Provider-flexible
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Connector stem */}
        <div className="flex flex-col items-center" aria-hidden="true">
          <div className="h-5 w-px bg-brand-300" />
          <div className="h-px w-48 sm:w-96 bg-brand-200" />
        </div>

        {/* Connected Consuming Application Categories */}
        <div className="grid w-full grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {SPOKES.map((spoke) => {
            const Icon = spoke.icon;
            return (
              <div
                key={spoke.label}
                className="flex items-center gap-3 rounded-xl border border-earth-200 bg-earth-50 px-3.5 py-3 transition-colors hover:border-brand-200 hover:bg-brand-50/30"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-earth-200 bg-white text-brand-600">
                  <Icon className="h-4 w-4" />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-earth-900">{spoke.label}</p>
                  <p className="text-xs text-earth-500">{spoke.tag}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
