import type { ReactNode } from "react";
import { Badge } from "./Badge";

interface SectionHeadingProps {
  eyebrow?: string;
  title: string;
  description?: string;
  align?: "left" | "center";
  badge?: ReactNode;
  className?: string;
}

export function SectionHeading({
  eyebrow,
  title,
  description,
  align = "left",
  badge,
  className = "",
}: SectionHeadingProps) {
  const alignment = align === "center" ? "mx-auto text-center items-center" : "items-start text-left";

  return (
    <div className={`flex max-w-3xl flex-col gap-3 ${alignment} ${className}`}>
      {(eyebrow || badge) && (
        <div className="flex flex-wrap items-center gap-2">
          {eyebrow && (
            <Badge tone="indigo" className="uppercase tracking-wider text-[11px] font-semibold">
              {eyebrow}
            </Badge>
          )}
          {badge}
        </div>
      )}
      <h2 className="text-3xl font-bold tracking-tight text-earth-900 sm:text-4xl sm:leading-[1.15]">
        {title}
      </h2>
      {description && (
        <p className="text-base leading-relaxed text-earth-500 sm:text-lg">{description}</p>
      )}
    </div>
  );
}
