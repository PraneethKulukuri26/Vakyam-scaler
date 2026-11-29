/** Flat animated sound bars (theme colours, no gradients). Static when reduced motion is on. */
export function VoiceBars({ size = "md", className = "" }: { size?: "sm" | "md" | "lg"; className?: string }) {
  const heights = [40, 70, 100, 60, 85, 45, 75, 55, 90, 50, 65, 35];
  const barWidth = size === "lg" ? "w-2.5" : size === "sm" ? "w-1" : "w-1.5";
  const boxHeight = size === "lg" ? "h-24" : size === "sm" ? "h-8" : "h-14";
  return (
    <div aria-hidden="true" className={`flex items-center justify-center gap-1 ${boxHeight} ${className}`}>
      {heights.map((h, i) => (
        <span
          key={i}
          className={`voice-bar ${barWidth} rounded-full ${i % 3 === 1 ? "bg-haldi-500" : "bg-brand-600"}`}
          style={{ height: `${h}%`, animationDelay: `${(i % 6) * 0.12}s` }}
        />
      ))}
    </div>
  );
}
