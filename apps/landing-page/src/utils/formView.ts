import type {
  FormContainer,
  FormFieldDef,
  FormGroupDef,
  FormValueEntry,
  Labels,
  VisibleIfDef,
} from "../types/forms";

export function lbl(labels: Labels | undefined, lang: string | null | undefined): string {
  if (!labels) return "";
  if (lang && labels[lang]) return labels[lang];
  return labels.en ?? Object.values(labels)[0] ?? "";
}

const YES_NO: Record<string, [string, string]> = {
  te: ["అవును", "లేదు"],
  hi: ["हाँ", "नहीं"],
  ta: ["ஆம்", "இல்லை"],
  kn: ["ಹೌದು", "ಇಲ್ಲ"],
  ml: ["അതെ", "ഇല്ല"],
};

export function yesNo(lang: string | null | undefined): [string, string] {
  return YES_NO[lang ?? ""] ?? ["Yes", "No"];
}

export function displayValue(
  field: FormFieldDef,
  value: FormValueEntry["value"] | undefined,
  lang: string | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "";
  if (field.options.length) {
    const codes = Array.isArray(value) ? value : [value];
    return codes
      .map((code) => {
        const opt = field.options.find((o) => o.code === String(code));
        return opt ? lbl(opt.labels, lang) : String(code);
      })
      .join(", ");
  }
  if (typeof value === "boolean") return yesNo(lang)[value ? 0 : 1];
  if (field.unit) return `${value} ${field.unit}`;
  return String(value);
}

export function isVisible(rule: VisibleIfDef | null, container: FormContainer | undefined): boolean {
  if (!rule) return true;
  const entry = container?.values?.[rule.field];
  if (!entry || entry.value === null || entry.value === undefined) return false;
  return rule.in.includes(String(entry.value));
}

export function itemSummary(
  group: FormGroupDef,
  item: FormContainer,
  index: number,
  lang: string | null | undefined,
): string {
  const parts = [`${lbl(group.item_labels, lang)} ${index + 1}`];
  for (const key of group.summary_fields) {
    const field = group.fields.find((f) => f.key === key);
    const entry = item.values?.[key];
    if (field && entry && entry.value !== null && entry.state !== "unknown") {
      parts.push(displayValue(field, entry.value, lang));
    }
  }
  return parts.join(" · ");
}

export function newIdempotencyKey(prefix = "frm"): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
