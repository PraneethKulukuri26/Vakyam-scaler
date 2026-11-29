import type { ReactNode } from "react";

type BadgeTone = "neutral" | "available" | "planned" | "indigo";

interface BadgeProps {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_STYLES: Record<BadgeTone, string> = {
  neutral: "bg-earth-100 text-earth-700 border-earth-200/80",
  available: "bg-leaf-50 text-leaf-700 border-leaf-200/80",
  planned: "bg-haldi-50 text-haldi-700 border-haldi-200/80",
  indigo: "bg-brand-50 text-brand-700 border-brand-200/80",
};

export function Badge({ children, tone = "neutral", className = "" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-tight ${TONE_STYLES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
