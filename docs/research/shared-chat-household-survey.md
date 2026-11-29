# Shared Claude Chat — Voice-First Household Survey (Hackathon Research)

Source: https://claude.ai/share/39be23a8-3cdd-4412-8f5d-6f9eb88e2c10 (extracted 2026-11-29).
Inline citation chips from the original page were removed; attachments (the hackathon brief image) were hidden by the share and are not included.

---

## User

Let me tell you more. So we have to build a voice first application for Indian users. Like instead of writing lists or instead of typing something, instead of filling out some long forms, we have to use this application. So let me tell you a scenario that I'm thinking. So let's say survey went to a population survey to a family. So he asked one of the member to tell details about the family. So that boy or someone just told like my there are four members in my family. So one is woman and three are men. So one is the head. So husband, and there are two children. So one children completed his intermediate, another children completed his BTech. So and their age is 24 and 23. I mean 23 and 18, and all of them ration cards, like all of them have other cards, and their ration cards are all and all of them have a ration card too, and they have passport as well. So these details was told by a boy. So from this, what we can extract? So there are other cards, and of all the four of them have other card, and one female and three are male. Three are male. Um, and all the other cards were updated and up to date, and all of them have ration card. So even passport also they have. So this metadata can be extracted from the just text itself. Like this what I want to develop. So I wanted to go through, like, you should act as a proper researcher for me. So I want to go to through Reddit and some open source platforms, public platforms, where already existing research have already done on this problem statement. So check all those and tell me once.

It is actually a hackathon problem statement. So already pinned the image. So check it once.

## Claude

I've read the brief. Your household-survey idea fits the "Public infrastructure and civic services" theme. In short: there's strong prior work on voice form-filling, but almost all of it asks one question per field. What you're describing is different: one person talks freely about the whole family, and the system builds a list of members from that. That's the gap you can claim.

One limit first: I couldn't search Reddit directly. The search tool rejected Reddit-only queries, and general searches didn't surface Reddit threads. What follows comes from arXiv papers, GitHub, Hugging Face, hackathon showcases (Devpost/Devfolio/dev.to), government sources and news.

### 1. Why the timing is good

Census 2027 is India's first digital census. It uses a GPS-enabled mobile app, satellite geotagging of buildings, and a self-enumeration portal at se.census.gov.in. The phase that counts people, Population Enumeration, is due in February 2027, and that's exactly where household member details are collected.

The current tools are typed forms, and they have known problems. Reporting notes that people with little tech experience, most of them rural, may find the online portal too much of an obstacle. Maharashtra saw only about 4% of households use self-enumeration in the first 15 days. One critic also notes that the portal and the enumerator app leave little to no room for correction.

That gives you a clear pitch: "Tell us about your family" in your own language, not a 30-field form.

### 2. The closest research: FormBharo (2026)

This is the paper to read first. FormBharo is a voice agent that fills a structured form over a phone call, pairing LLMs with deterministic, rule-based validation and flow control. It is being piloted with ARMMAN to enrol low-income, Hindi-speaking mothers in antenatal and postnatal care.

What they learned that applies to you:

- **Speech errors carry through.** Form completion drops by up to about 41 percentage points when the LLM gets error-prone real-speech transcripts instead of clean ones.
- **Hard-coded rules recover a lot.** The rule layer fixed cases like a model returning numbers as strings. Their main recommendation is to use LLMs only for interpretation, extraction and phrasing, and keep validation, retries, branching and flow control rule-based.
- **Word error rate (WER) is misleading for Indian languages.** The model with the best WER had the second-worst LLM-WER. Judge your system on whether the fields come out right, not on the transcript.
- **Gaps they leave open.** Their test answers were scripted and well-formed, with no self-corrections, and only in Hindi. Your free-form, multi-person narration addresses exactly that.

They also released an open benchmark, FormVoiceAgentBench, which you can cite.

### 3. Related work worth knowing

- **Sakhi** (solo build, dev.to). A Hindi voice-to-form tool for ASHA health workers: Hindi audio → Whisper-Large → Hindi normalization → Gemma with function calling to extract the form. A good reference for an offline or low-cost design.
- **AI telephone surveys.** An LLM-based telephone survey system reached data quality close to human-led standards on structured questions. Another study ran a 123-question survey with branching logic through an AI interviewer, but it was in English and in the US.
- **Jugalbandi** (Microsoft + AI4Bharat). Runs on WhatsApp to make government schemes accessible in multiple languages. It answers questions rather than collecting data, but shows WhatsApp voice notes work as a channel.
- **Hackathon projects you'll be compared against:** FormWhisper fills complex PDF forms entirely by speaking; Vaarta extracts fields from an uploaded scanned form, fills them through a Hindi voice chat, and sends the completed PDF on WhatsApp. Both still go field by field. Neither builds a family roster.

### 4. Speech-to-text building blocks

| Option | What it is | Notes |
|---|---|---|
| Sarvam Saaras (API) | Transcription across 22 Indian languages; handles background noise, accents and mid-sentence language switching | Easiest for a hackathon. Has a free tier. |
| AI4Bharat IndicConformer (open source) | ASR models for all 22 official Indian languages, MIT licensed | Self-hostable; good for a "no vendor lock-in" story. |
| IndicWhisper (open source) | Lowest WER on 39 of 59 Vistaar benchmarks | Large variance: WER from 13.6 in Hindi to 48 in Sanskrit. |
| Bhashini (government) | Real-time speech-to-text over a WebSocket API | Signals alignment with Digital India. |

### 5. What your example shows about the hard parts

- **Statements about everyone.** "All of them have Aadhaar" has to be applied to each of the 4 members.
- **Inferring from relationships.** "1 woman, 3 men, husband is head, 2 children" means the woman is the wife, and both children are male.
- **Not making things up.** The parents' ages were never said, so they must stay empty and trigger a follow-up question ("What is the head's age?"), not get guessed.
- **Turning local terms into standard values.** "Intermediate" → "Class 12"; "BTech" → "Graduate". Use fixed code lists so the output matches the government schema.
- **Consistency checks.** Total of 4 must equal 1 female + 3 male; a child can't be older than a parent; an 18-year-old can't have a BTech yet. These should be hard-coded rules, as FormBharo recommends, not left to the LLM.

### 6. Suggested core flow (one flow, end to end, as the brief asks)

Speak freely → speech-to-text (Saaras/Bhashini) → LLM extracts into a fixed member-list schema → rule checks → spoken follow-up questions only for missing or conflicting fields → read-back in the user's language ("4 members: ... correct?") → editable card → submit

Two smaller points: store only whether someone has Aadhaar, ration card or passport, never the numbers. And log a confidence level for each field so an enumerator can verify low-confidence ones, which matches how the Census already has enumerators confirm self-enumerated data.

Sources: FormBharo (arXiv 2608.06027); Sakhi: Hindi voice-to-form for ASHA workers; AI4Bharat IndicConformer; Vistaar / IndicWhisper; Sarvam STT docs; Bhashini ASR API.

---

## User

Yeah, as per the problem statement stated, am I going in a right path?

## Claude

Yes, you're on the right path. Your idea meets every part of the brief:

- **"The main task is done by speaking."** Describing the family out loud is the task. That's stronger than the many entries that just add a mic button to a form.
- **"Something people do today by typing, tapping or filling forms."** Census self-enumeration and household surveys are long typed forms. The 4% uptake in Maharashtra shows that form isn't working for many people.
- **"Pick one theme, then a real problem within it."** The theme is Public infrastructure and civic services. The problem is household enumeration, which is in the news because Census 2027 is happening right now.
- **"One core flow that works end to end."** Talk → extract → ask about gaps → read back → confirm is exactly one flow.

There are three things to sharpen, or the judges may poke holes:

1. **Decide who is speaking.** In your scenario, the boy talks and the surveyor fills the form. Is your user the citizen filling in their own household details, or the enumerator recording the conversation? Pick one. The citizen version fits "voice-first for India" better. The enumerator version is easier to justify on productivity. Don't try to do both.
2. **Base it on a real form.** The Census doesn't ask whether people have Aadhaar, a ration card or a passport. Those fit a welfare or family-register survey better. Either match your fields to the actual Census population questions (name, relation to head, sex, age, marital status, education, occupation), or say it's a scheme-eligibility household survey. If the fields obviously come from a real government form, your project is much harder to dismiss.
3. **Make it voice in and voice out.** The read-back and the follow-up questions ("You didn't mention the head's age. How old is he?") should be spoken in the user's language, not just shown on screen. The person filling it in may not be able to read the form at all.

On scope: you have about two days, so cut hard.

- Support one or two languages well, for example Hindi plus Hinglish, or Telugu plus English, rather than claiming 22.
- Build an extractor for one schema: the member list plus a few household fields.
- Code the consistency checks as plain rules: the member count adds up, children are younger than parents, education fits the age.
- Have your demo moment ready: one person speaks for 30 seconds, then a complete, checked family table appears, and the app asks only about what's missing.

Where most competing entries will fall short is that they still go field by field. Yours turns free-form talk about a whole family into a structured table. Put that front and centre in your pitch.

---

## User

So let me tell in detail how I'm doing it. So there are two layers. So one layer is engine, voice engine. Here voice engine is common for everything. So for kirana shops, for form films, for lists, everything. So that voice engine is common. So I'm using Servam API for the voice engine, where it builds on a 22 Indian languages, and I've tried out some benchmarks and the Servam like topped it on everything. So I'm using it. So I'm using Servam API for the STT. So for HTTP server is good, and for the next layer, I'm giving this text as an input one. So for the next layer, it might be anything. So it might be generating list for kirana shops. So it might be filling out forms for survey forms like surveys and all. So it might be anything, irrespective of voices. So, I'm giving this text as an input to the next layer. So the next layer might be anything. So it's just a plugin. So I'm thinking like this. And also I want to mention one thing. If you have any doubts, you can ask. And if you feel something is not working out, or if you feel anything should be anything, I mean, any improvement is needed or any improvement is required, you can tell.

## Claude

Splitting it into a shared voice engine and swappable use-case plugins is sound engineering, and Sarvam is a reasonable choice. I'd push back on a few things, though. They matter for both the judging and the build.

### 1. Pitch one flow, even though you built a platform

The brief says "One core flow that works end to end. Not a full product." If your demo shows "kirana lists, surveys, forms, anything," it can read as a broad platform with shallow demos, which is exactly what the brief warns against.

Keep the plugin architecture, but demo and pitch only the household survey plugin, and make it excellent. Mention reusability in one slide: "the same engine powers kirana lists next." That turns your architecture into a strength without diluting the demo.

### 2. Plain text between the layers isn't enough

If the engine only passes a text string to the plugin, you lose information the plugin needs. Pass a structured object instead:

- **Language code**, so the plugin knows how to reply and how to read local terms like "intermediate"
- **Confidence**, so low-confidence fields (especially numbers) can be flagged or re-asked
- **Original transcript plus an optional English translation.** Sarvam can also translate speech straight to English, which makes extraction easier, but you'd lose names and local words. Keep both.

### 3. The engine has to go both directions

Right now the engine does speech → text and stops. A voice-first app also needs the reverse: the plugin says "ask about the head's age" and the engine speaks it with Sarvam's text-to-speech (Bulbul). So the contract becomes:

- Engine → plugin: `{transcript, translation, lang, confidence}`
- Plugin → engine: `{extracted_data, missing_fields, next_prompt_to_speak, done: true/false}`

The engine loops until the plugin says it's done. That loop is your core flow, so it belongs in the shared engine, not in each plugin.

### 4. Check the audio-length limits

Sarvam's normal REST endpoint is for quick responses under 30 seconds. Someone describing a family of four can easily talk for longer. Your options:

- Use WebSocket streaming, which also lets you show live captions (good for the demo)
- Use the Batch API for long recordings
- Cut the recording into chunks under 30 seconds at pauses

Test this before the demo, not during it.

### 5. Your benchmark doesn't measure what matters

Sarvam topping word error rate (WER) is a good sign, but your app succeeds or fails on field accuracy: did "teis" come out as 23? Did "intermediate" become Class 12? Record 10–15 sample family descriptions with teammates, in your target languages and with Hinglish, and measure how many fields come out right. That one number is a much stronger slide than a generic WER chart.

### 6. The plugin layer is where your differentiation lives

Inside the survey plugin you need an LLM with a fixed output schema, plus rule-based checks on top: member counts add up, children are younger than parents, education fits the age. The voice engine is something anyone can assemble from APIs. This layer is what makes your project yours, so that's where most of your remaining time should go.

To give more specific advice, I need two answers from you:

- Which LLM are you using for the plugin layer? (Sarvam's own LLMs would keep the whole stack Indian, which is a nice talking point.)
- Who speaks into the app, the citizen or the enumerator, and in which one or two languages will you demo?

---

## User

If you want to add any other points for this problem statement, what you will add, so that you feel that your problem statement or your solution gets more edge on others.

## Claude

If I were building this to win, here's what I'd add, sorted by impact versus effort with two days left.

### Must-have (big edge, doable in two days)

1. **Corrections by voice.** People correct themselves all the time: "the younger one is 18... no wait, 19." Or after the read-back: "No, my mother has a passport, not my father." Your system should update just that one field without starting over. The FormBharo paper says outright that it didn't handle self-corrections, so you can claim this gap directly. Show it live in the demo.
2. **Each field shows its proof.** For every extracted field, keep the exact words it came from. Tap "Age: 23" and it highlights "ek 23 ka hai" in the transcript, or replays that audio clip. For government data, trust is everything. This answers the judge's obvious question, "what if the AI makes it up?", before they ask it. It's cheap to build: have the LLM return a `source_quote` with each field.
3. **The table fills in live while they talk.** Stream the speech-to-text and run extraction every few seconds, so family member cards appear and fill as the person speaks. Visually, that's the moment people remember from a demo.
4. **Follow-ups only for real gaps.** Don't ask all 15 questions. Ask only what's missing or contradictory ("You said 4 members but described 5. Who did I miss?"). Then end with a spoken read-back in their language for a final yes.
5. **Hard numbers in your pitch.** Two numbers beat any feature list:
   - Field accuracy on your 10–15 recorded test families, e.g. "94% of fields correct"
   - Time saved: have a few people fill the same household by typing on a form versus speaking. Something like "4 minutes 30 seconds down to 50 seconds" is very persuasive.

### Nice-to-have (if time allows)

6. **Highlight uncertain fields.** Show low-confidence fields in yellow so a human (the enumerator, or the user) confirms only those. AI does the bulk, a person checks the unsure parts.
7. **Privacy built into the design.** Ask for consent by voice at the start, store only whether someone has an ID document (never the number), and show a "here's exactly what we saved" screen at the end. Mention India's data protection law (the DPDP Act) in one line. Judges for civic-tech themes do notice this.
8. **Output in the official format.** Export JSON or CSV using the actual government field codes (relation-to-head codes, education codes). That signals "this can plug into the real system tomorrow," not just "nice demo."

### Pitch-only (roadmap slide, don't build)

- **No-smartphone access:** a missed-call / phone-line (IVR) version or WhatsApp voice notes, using the same engine. India's hardest-to-reach users often don't have smartphones.
- **Offline mode** for enumerators in low-network areas, syncing later.
- **Several family members talking at once,** with each voice identified, so the mother can correct the son mid-sentence.
- **The same engine, new plugins:** kirana lists, scheme eligibility, health registers. This is where your architecture story pays off.

### The single biggest edge

If you do only three things: voice corrections, proof behind every field, and the live-filling table. Together they show your system is accurate, trustworthy and voice-first, which covers most of what other teams' demos will be missing.
