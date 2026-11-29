import { useState } from "react";
import {
  ArrowRight,
  BookOpen,
  ClipboardList,
  ListChecks,
  Mic,
} from "lucide-react";
import { Container } from "../../components/layout/Container";
import { Button } from "../../components/ui/Button";
import { VoiceBars } from "../../components/illustrations/VoiceBars";
import { useAuth } from "../../hooks/useAuth";

/** One spoken sentence and what Vakyam writes for each tool (static, flat example). */
const DEMOS = [
  {
    key: "khata",
    tab: "Credit book",
    icon: BookOpen,
    who: "For shops & small businesses",
    said: "రాము నిన్న రాత్రి పెరుగు ప్యాకెట్ పది, ఇవాళ పొద్దున్న ఏడింటికి షాంపూ డెబ్బై, అప్పు రాయి",
  },
  {
    key: "list",
    tab: "List",
    icon: ListChecks,
    who: "For homes, shops & offices",
    said: "दो किलो चावल, एक किलो अरहर दाल, आधा किलो चीनी, और दो साबुन",
  },
  {
    key: "form",
    tab: "Survey",
    icon: ClipboardList,
    who: "For field, health & community workers",
    said: "We are four at home. I am Ramesh, 45, farmer. My wife Sunitha is 40. All of us have Aadhaar.",
  },
] as const;

function KhataResult() {
  const rows = [
    { what: "పెరుగు ప్యాకెట్", when: "నిన్న 9:00 PM", amount: "+₹10" },
    { what: "షాంపూ", when: "ఈరోజు 7:00 AM", amount: "+₹70" },
  ];
  return (
    <>
      <table className="w-full text-left text-sm">
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.what}
              className="border-t border-earth-100 align-top first:border-t-0"
            >
              <td className="indic-script py-2 pr-2 font-semibold text-earth-900">
                రాము
              </td>
              <td className="indic-script py-2 pr-2 text-earth-600">
                {r.what}
                <span className="block text-xs text-earth-400">{r.when}</span>
              </td>
              <td className="whitespace-nowrap py-2 text-right font-bold text-sindoor-600">
                {r.amount}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex items-center justify-between rounded-xl border border-earth-200 px-3 py-2.5">
        <span className="indic-script text-sm text-earth-600">
          రాము బాకీ · Ramu owes
        </span>
        <span className="text-xl font-bold text-sindoor-600">₹80</span>
      </div>
    </>
  );
}

function ListResult() {
  const groups = [
    {
      name: "किराना",
      items: ["चावल · 2 kg", "अरहर दाल · 1 kg", "चीनी · 0.5 kg"],
    },
    { name: "घर का सामान", items: ["साबुन · 2"] },
  ];
  return (
    <div className="space-y-3">
      {groups.map((g) => (
        <div key={g.name}>
          <p className="indic-script border-b border-earth-200 pb-1 text-sm font-semibold text-brand-700">
            {g.name}
          </p>
          <ul className="mt-1.5 space-y-1">
            {g.items.map((item) => (
              <li
                key={item}
                className="indic-script flex items-center gap-2 text-sm text-earth-800"
              >
                <span
                  className="h-4 w-4 shrink-0 rounded border border-earth-300"
                  aria-hidden="true"
                />
                {item}
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-xs text-earth-500">
        4 items · share as image, PDF or WhatsApp text
      </p>
    </div>
  );
}

function FormResult() {
  const members = [
    { name: "Ramesh", detail: "Head · 45 · Farmer · Aadhaar ✓" },
    { name: "Sunitha", detail: "Wife · 40 · Aadhaar ✓" },
  ];
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-sm">
        <span className="font-semibold text-earth-900">Household survey</span>
        <span className="text-earth-500">Family size: 4</span>
      </div>
      <ul className="space-y-1.5">
        {members.map((m) => (
          <li
            key={m.name}
            className="rounded-lg border border-earth-200 px-3 py-2 text-sm"
          >
            <span className="font-semibold text-earth-900">{m.name}</span>
            <span className="block text-xs text-earth-600">{m.detail}</span>
          </li>
        ))}
      </ul>
      <p className="rounded-lg bg-haldi-50 px-3 py-2 text-sm text-haldi-800">
        2 more members to add: it will ask for them.
      </p>
    </div>
  );
}

function ToolDemo() {
  const [active, setActive] = useState(0);
  const demo = DEMOS[active];
  return (
    <div className="rounded-2xl border border-earth-200 bg-white">
      <div
        className="grid grid-cols-3 border-b border-earth-200"
        role="tablist"
        aria-label="What Vakyam can write"
      >
        {DEMOS.map((d, i) => {
          const Icon = d.icon;
          return (
            <button
              key={d.key}
              type="button"
              role="tab"
              aria-selected={i === active}
              onClick={() => setActive(i)}
              className={`flex items-center justify-center gap-1 whitespace-nowrap px-1.5 py-3 text-xs font-semibold sm:gap-1.5 sm:px-2 sm:text-sm ${i === active ? "border-b-2 border-brand-600 text-brand-700" : "border-b-2 border-transparent text-earth-500 hover:text-earth-800"}`}
            >
              <Icon className="h-4 w-4" />
              {d.tab}
            </button>
          );
        })}
      </div>

      <div className="space-y-4 p-4">
        <p className="text-xs font-medium uppercase tracking-wider text-haldi-700">
          {demo.who}
        </p>
        <div className="flex items-start gap-3 rounded-xl bg-earth-50 p-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white">
            <Mic className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="indic-script text-[15px] leading-relaxed text-earth-800">
              &ldquo;{demo.said}&rdquo;
            </p>
            <VoiceBars size="sm" className="mt-1 justify-start" />
          </div>
        </div>
        {demo.key === "khata" ? (
          <KhataResult />
        ) : demo.key === "list" ? (
          <ListResult />
        ) : (
          <FormResult />
        )}
      </div>
    </div>
  );
}

export function HomeHero() {
  const { user } = useAuth();
  const start = user
    ? user.onboarding_completed
      ? "/workspace"
      : "/onboarding"
    : "/login";
  return (
    <section className="border-b border-earth-200 bg-earth-50 pt-12 pb-16 sm:pt-16 sm:pb-20">
      <Container>
        <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <p className="indic-script text-sm font-semibold text-brand-600">
              మాట్లాడండి · बोलिए · பேசுங்கள் · Speak
            </p>
            <h1 className="mt-3 text-4xl font-bold leading-[1.1] text-earth-900 sm:text-5xl">
              Speak in your language.
              <br />
              Vakyam writes it down.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-earth-600">
              Credit books, lists and survey forms, filled just by talking. For
              anyone whose hands are busy and whose language is not
              English-first: shopkeepers, families, field and health workers,
              teachers.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Button to={start} size="lg">
                Get started
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button href="#how-it-works" variant="secondary" size="lg">
                How it works
              </Button>
            </div>
            <ul className="mt-8 grid max-w-xl grid-cols-1 gap-2 text-sm text-earth-600 sm:grid-cols-3">
              <li className="border-l-2 border-haldi-400 pl-3">
                5 Indian languages + English, mixed too
              </li>
              <li className="border-l-2 border-haldi-400 pl-3">
                Asks when unsure, never guesses
              </li>
              <li className="border-l-2 border-haldi-400 pl-3">
                Share on WhatsApp in one tap
              </li>
            </ul>
          </div>
          <div className="lg:col-span-6">
            <ToolDemo />
          </div>
        </div>
      </Container>
    </section>
  );
}
