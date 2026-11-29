interface VakyamLogoProps {
  className?: string;
}

export function VakyamLogo({ className = "" }: VakyamLogoProps) {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width="30"
        height="30"
        viewBox="0 0 32 32"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect width="32" height="32" rx="8" fill="#7D2822" />
        <rect x="7" y="13" width="2.6" height="6" rx="1.3" fill="white" fillOpacity="0.82" />
        <rect x="11.4" y="9" width="2.6" height="14" rx="1.3" fill="white" />
        <rect x="15.8" y="11" width="2.6" height="10" rx="1.3" fill="white" fillOpacity="0.9" />
        <path
          d="M21 10.5L23.7 21.5L26.4 10.5"
          stroke="#F3DA97"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="font-[var(--font-display)] text-lg font-bold tracking-tight text-earth-900">
        Vakyam
      </span>
    </span>
  );
}
