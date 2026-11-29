import {
  ArrowRight,
  BookOpen,
  Check,
  ClipboardList,
  ListChecks,
  Mic,
  Share2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Reveal } from "../../components/animations/Reveal";
import { Container } from "../../components/layout/Container";
import { useAuth } from "../../hooks/useAuth";

function SectionTitle({
  kicker,
  title,
  intro,
}: {
  kicker: string;
  title: string;
  intro?: string;
}) {
  return (
    <div className="max-w-2xl">
      <p className="text-sm font-semibold uppercase tracking-wider text-haldi-700">
        {kicker}
      </p>
      <h2 className="mt-2 text-3xl font-bold leading-tight text-earth-900 sm:text-4xl">
        {title}
      </h2>
      {intro && (
        <p className="mt-3 text-lg leading-relaxed text-earth-600">{intro}</p>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ what you can do */

const FEATURES = [
  {
    icon: BookOpen,
    image: "/images/indian-kirana-real.jpg",
    imageAlt: "Kirana shop counter with groceries",
    title: "Voice credit book",
    native: "ఖాతా పుస్తకం · उधार खाता",
    forWho: "Shopkeepers, vendors, wholesalers, tailors, mechanics",
    text: "Say who took what on credit, or who paid. Every customer's balance updates by itself.",
    points: [
      "Items, quantities, prices and the time they took it",
      "Polite WhatsApp reminders in your language",
      "A private link where each customer sees their own account",
    ],
    tryIt: "“రమేష్ బియ్యం నూట ఇరవై అప్పు, లక్ష్మి 500 కట్టింది”",
  },
  {
    icon: ListChecks,
    image: "/images/indian-market-bright.jpg",
    imageAlt: "Indian vegetable market stall",
    title: "Lists for home and work",
    native: "జాబితా · सूची",
    forWho: "Families, shops, hostels, offices, events",
    text: "Speak your order and get a neat list, grouped by category, ready to share.",
    points: [
      "Telugu units like కట్ట and పావు కిలో understood",
      "Tick items off while shopping, by voice too",
      "Send as image, PDF or WhatsApp text",
    ],
    tryIt: "“2 kg kandi pappu, 1 kg minapappu, oka 25 kg rice bag”",
  },
  {
    icon: ClipboardList,
    image: "/images/indian-farmer-real.jpg",
    imageAlt: "Farmer in a field",
    title: "Survey and record forms",
    native: "ఫారం · फ़ॉर्म",
    forWho: "ASHA & anganwadi workers, surveyors, NGOs, teachers, clinics",
    text: "Fill household surveys, measurements and registers by talking. Photograph any paper form to make it a voice form.",
    points: [
      "Asks only for what is still missing",
      "Shows the exact words behind every answer",
      "Works from a photo, PDF or ODK/Kobo form",
    ],
    tryIt: "“మా ఇంట్లో నలుగురు. నేను రమేష్, 45 ఏళ్ళు, వ్యవసాయం…”",
  },
];

export function HomeFeatures() {
  return (
    <section id="features" className="bg-white py-16 sm:py-20">
      <Container>
        <SectionTitle
          kicker="What you can do"
          title="One voice, three everyday tools"
          intro="At the counter, at home, in the field or at the doorstep: wherever hands are busy and typing is slow."
        />
        <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-3">
          {FEATURES.map((f, i) => {
            const Icon = f.icon;
            return (
              <Reveal key={f.title} delay={i * 0.05}>
                <article className="flex h-full flex-col overflow-hidden rounded-2xl border border-earth-200 bg-earth-50">
                  <img
                    src={f.image}
                    alt={f.imageAlt}
                    className="h-44 w-full object-cover"
                    loading="lazy"
                  />
                  <div className="flex flex-1 flex-col p-5">
                    <div className="flex items-center gap-2.5">
                      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
                        <Icon className="h-5 w-5" />
                      </span>
                      <div>
                        <h3 className="text-lg font-bold text-earth-900">
                          {f.title}
                        </h3>
                        <p className="indic-script text-xs text-earth-500">
                          {f.native}
                        </p>
                      </div>
                    </div>
                    <p className="mt-3 text-sm font-medium text-haldi-800">
                      For: {f.forWho}
                    </p>
                    <p className="mt-2 text-[15px] leading-relaxed text-earth-700">
                      {f.text}
                    </p>
                    <ul className="mt-3 space-y-1.5 text-sm text-earth-600">
                      {f.points.map((p) => (
                        <li key={p} className="flex gap-2">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-leaf-600" />
                          <span className="indic-script">{p}</span>
                        </li>
                      ))}
                    </ul>
                    <p className="indic-script mt-auto rounded-xl border border-dashed border-earth-300 bg-white px-3 py-2 pt-2 text-sm text-earth-700">
                      <span className="mr-1 font-semibold text-haldi-700">
                        Try:
                      </span>
                      {f.tryIt}
                    </p>
                  </div>
                </article>
              </Reveal>
            );
          })}
        </div>
      </Container>
    </section>
  );
}

/* ------------------------------------------------------------------ how it works */

const STEPS = [
  {
    icon: Mic,
    title: "Tap and speak",
    text: "One big button. Talk the way you talk to a customer, in your language or mixed with English.",
  },
  {
    icon: Sparkles,
    title: "Vakyam writes it down",
    text: "It understands names, amounts, items and time. If something is unclear, it asks instead of guessing.",
  },
  {
    icon: Share2,
    title: "Check and share",
    text: "See what was written, with your own words as proof. Undo in one tap, or share on WhatsApp.",
  },
];

export function HomeSteps() {
  return (
    <section
      id="how-it-works"
      className="border-y border-earth-200 bg-earth-50 py-16 sm:py-20"
    >
      <Container>
        <SectionTitle kicker="How it works" title="Speak, check, done" />
        <ol className="mt-10 grid grid-cols-1 gap-5 md:grid-cols-3">
          {STEPS.map((s, i) => {
            const Icon = s.icon;
            return (
              <Reveal key={s.title} delay={i * 0.05}>
                <li className="h-full rounded-2xl border border-earth-200 bg-white p-6">
                  <div className="flex items-center gap-3">
                    <span className="flex h-10 w-10 items-center justify-center rounded-full border-2 border-brand-600 text-lg font-bold text-brand-600">
                      {i + 1}
                    </span>
                    <Icon className="h-5 w-5 text-haldi-600" />
                  </div>
                  <h3 className="mt-4 text-xl font-bold text-earth-900">
                    {s.title}
                  </h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-earth-600">
                    {s.text}
                  </p>
                </li>
              </Reveal>
            );
          })}
        </ol>
      </Container>
    </section>
  );
}

/* ------------------------------------------------------------------ languages */

const LANGUAGES = [
  { native: "తెలుగు", english: "Telugu", sample: "ముప్పై రూపాయలు అప్పు" },
  { native: "हिन्दी", english: "Hindi", sample: "ढाई सौ उधार" },
  { native: "தமிழ்", english: "Tamil", sample: "முன்னூறு ரூபாய் கடன்" },
  { native: "ಕನ್ನಡ", english: "Kannada", sample: "ಇನ್ನೂರು ರೂಪಾಯಿ ಸಾಲ" },
  { native: "മലയാളം", english: "Malayalam", sample: "നൂറ്റമ്പത് രൂപ കടം" },
  {
    native: "English",
    english: "and mixed",
    sample: "Ramesh ki rendu kilo rice",
  },
];

export function HomeLanguages() {
  return (
    <section id="languages" className="bg-white py-16 sm:py-20">
      <Container>
        <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <SectionTitle
              kicker="Languages"
              title="Your language, the way you really speak it"
              intro="Mix languages in one sentence, use local units and spoken numbers. డెబ్బై ఐదు, ढाई सौ, one fifty: all understood."
            />
            <ul className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-3">
              {LANGUAGES.map((l) => (
                <li
                  key={l.native}
                  className="rounded-xl border border-earth-200 bg-earth-50 p-3"
                >
                  <p className="indic-script text-lg font-bold text-earth-900">
                    {l.native}
                  </p>
                  <p className="text-xs text-earth-500">{l.english}</p>
                  <p className="indic-script mt-2 text-sm text-brand-700">
                    &ldquo;{l.sample}&rdquo;
                  </p>
                </li>
              ))}
            </ul>
          </div>
          <div className="lg:col-span-5">
            <figure className="overflow-hidden rounded-2xl border border-earth-200">
              <img
                src="/images/indian-warli-art.jpg"
                alt="Warli folk art showing village life"
                className="h-80 w-full object-cover"
                loading="lazy"
              />
              <figcaption className="bg-earth-50 px-4 py-3 text-sm text-earth-600">
                Made for every community voice, from city counters to village
                doorsteps.
              </figcaption>
            </figure>
          </div>
        </div>
      </Container>
    </section>
  );
}

/* ------------------------------------------------------------------ trust */

const PROMISES = [
  {
    title: "Asks instead of guessing",
    text: "No price said? It asks “how much?”. A survey answer missing? It asks only for that one.",
  },
  {
    title: "Proof for every answer",
    text: "Every entry and form answer keeps the words you said, so anyone can check it later.",
  },
  {
    title: "Undo anything",
    text: "Every voice entry can be undone exactly. Corrections keep the old value on record.",
  },
  {
    title: "Private by default",
    text: "Each account sees only its own data. Shared customer links show only that customer, and can be stopped any time.",
  },
];

export function HomeTrust() {
  return (
    <section
      id="trust"
      className="border-y border-earth-200 bg-earth-50 py-16 sm:py-20"
    >
      <Container>
        <SectionTitle
          kicker="Careful by design"
          title="It asks instead of guessing"
          intro="The AI only suggests. Plain rules check every amount, name and answer before anything is saved."
        />
        <div className="mt-10 grid grid-cols-1 gap-4 sm:grid-cols-2">
          {PROMISES.map((p) => (
            <div
              key={p.title}
              className="flex gap-3 rounded-2xl border border-earth-200 bg-white p-5"
            >
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-leaf-600" />
              <div>
                <h3 className="text-base font-bold text-earth-900">
                  {p.title}
                </h3>
                <p className="mt-1 text-[15px] leading-relaxed text-earth-600">
                  {p.text}
                </p>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-6 rounded-xl border border-haldi-200 bg-haldi-50 px-4 py-3 text-sm text-haldi-800">
          Tested in real Indian speech: the credit book on 60 shop sentences
          (returns, corrections, same-name customers, spoken times) with every
          rupee accounted for, and household surveys in Telugu, Hindi and
          English with 98.9% of answers right and nothing made up.
        </p>
      </Container>
    </section>
  );
}

/* ------------------------------------------------------------------ call to action */

export function HomeCTA() {
  const { user } = useAuth();
  const start = user
    ? user.onboarding_completed
      ? "/workspace"
      : "/onboarding"
    : "/login";
  return (
    <section className="bg-white py-16 sm:py-20">
      <Container>
        <div className="overflow-hidden rounded-2xl border border-brand-800 bg-brand-700 text-center text-white">
          <div aria-hidden="true" className="kolam-border bg-brand-800" />
          <div className="px-6 py-12 sm:px-12">
            <h2 className="text-3xl font-bold text-white sm:text-4xl">
              Put the notebook down. Just speak.
            </h2>
            <p className="indic-script mx-auto mt-3 max-w-xl text-lg text-brand-100">
              మీ పని, మీ భాషలో · आपका काम, आपकी भाषा में
            </p>
            <div className="mt-7 flex justify-center">
              <Link
                to={start}
                className="inline-flex h-12 items-center gap-2 rounded-lg bg-white px-6 text-base font-semibold text-brand-700 hover:bg-earth-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-haldi-300"
              >
                Get started
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}
