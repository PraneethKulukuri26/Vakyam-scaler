import {
  Briefcase,
  ClipboardCheck,
  GraduationCap,
  HeartPulse,
  ShoppingBag,
  Sprout,
  Wrench,
} from "lucide-react";

interface UseCaseVisualProps {
  id: string;
}

const USE_CASE_MEDIA: Record<
  string,
  {
    src: string;
    alt: string;
    tag: string;
    imgClass?: string;
    summaryLeft: string;
    summaryRight: string;
    icon: typeof Wrench;
  }
> = {
  "automotive-workshops": {
    src: "/images/indian-workbench-real.jpg",
    alt: "Mechanical parts and tools arranged on a busy repair workbench",
    tag: "Workshop Bay · Job Card",
    summaryLeft: "Front brake squeal",
    summaryRight: "Pad set + DOT-4 fluid",
    icon: Wrench,
  },
  "retail-small-business": {
    src: "/images/indian-kirana-real.jpg",
    alt: "Shelves and spice sacks inside a neighborhood Indian kirana grocery store",
    tag: "Kirana Counter Order",
    summaryLeft: "Basmati Rice x5",
    summaryRight: "Cooking Oil x2",
    icon: ShoppingBag,
  },
  "field-operations": {
    src: "/images/indian-tailor-real.jpg",
    alt: "Indian artisan working hands-busy at a sewing machine in a local workshop",
    tag: "Craft & Field Note",
    summaryLeft: "Custom stitch log",
    summaryRight: "Saved hands-free",
    imgClass: "object-top",
    icon: ClipboardCheck,
  },
  healthcare: {
    src: "/images/indian-clinic-real.jpg",
    alt: "Indian clinician speaking with a mother and child at a local health clinic",
    tag: "Clinic Intake Summary",
    summaryLeft: "Fever (2 days)",
    summaryRight: "Lab review next",
    imgClass: "object-top",
    icon: HeartPulse,
  },
  agriculture: {
    src: "/images/indian-farmer-real.jpg",
    alt: "Indian farmer standing in a green cauliflower crop field",
    tag: "Farm Log · Paddy Plot",
    summaryLeft: "Nutrient applied",
    summaryRight: "Check Friday",
    imgClass: "object-top",
    icon: Sprout,
  },
  education: {
    src: "/images/indian-classroom-real.jpg",
    alt: "Indian teacher guiding school students seated at wooden desks in a sunlit classroom",
    tag: "Class Remark · Grade 6",
    summaryLeft: "Ananya · Science",
    summaryRight: "Circuit practice",
    icon: GraduationCap,
  },
  "enterprise-office": {
    src: "/images/indian-office-real.jpg",
    alt: "Indian professionals and team members collaborating at conference tables",
    tag: "Regional Hub · Office",
    summaryLeft: "Hyderabad Hub",
    summaryRight: "Checklist sent",
    imgClass: "object-center",
    icon: Briefcase,
  },
};

export function UseCaseVisual({ id }: UseCaseVisualProps) {
  const media = USE_CASE_MEDIA[id] ?? USE_CASE_MEDIA["enterprise-office"];
  const Icon = media.icon;

  return (
    <div className="overflow-hidden rounded-xl border border-earth-200 bg-earth-50">
      <div className="relative aspect-16/10 w-full overflow-hidden bg-earth-100">
        <img
          src={media.src}
          alt={media.alt}
          className={`h-full w-full object-cover ${media.imgClass ?? "object-center"}`}
        />
        <span className="absolute top-2.5 left-2.5 inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-[11px] font-semibold text-brand-900 shadow-xs ">
          <Icon className="h-3 w-3 text-brand-600" />
          {media.tag}
        </span>
      </div>
      <div className="flex items-center justify-between gap-2 border-t border-earth-200 bg-white px-3 py-2 text-[11px]">
        <span className="truncate font-medium text-earth-900">{media.summaryLeft}</span>
        <span className="shrink-0 font-semibold text-brand-600">{media.summaryRight}</span>
      </div>
    </div>
  );
}
