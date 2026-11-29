/** Labels for bringing in a new form (photo/PDF or XLSForm) and reviewing it before use. */
export interface ImportLabels {
  newForm: string;
  fromPhoto: string;
  fromPhotoHint: string;
  fromXls: string;
  fromXlsHint: string;
  reading: string;
  readingHint: string;
  waitingReview: string;
  reviewTitle: string;
  reviewHint: string;
  reviewHintVoice: string;
  formName: string;
  section: string;
  repeats: string;
  itemName: string;
  question: string;
  required: string;
  removeQuestion: string;
  choices: string;
  notesTitle: string;
  publishStart: string;
  publishing: string;
  saving: string;
  deleteDraft: string;
  confirmDelete: string;
  privacy: string;
  yourForms: string;
  types: Record<string, string>;
  speakForm: string;
  speakFormHint: string;
  speakExample: string;
  listening: string;
  designing: string;
  typeInstead: string;
  describePlaceholder: string;
  makeForm: string;
  libraryTitle: string;
  libraryHint: string;
  builtIn: string;
  filledTimes: string;
  questionsCount: string;
  noForms: string;
  manageForms: string;
  saveForm: string;
  savedEverywhere: string;
  fromVoice: string;
  fromPaper: string;
  fromXlsShort: string;
}

const EN: ImportLabels = {
  speakForm: "Say what the form should ask",
  speakFormHint: "Tap and speak — we make the form for you",
  speakExample: "Example: “Name, age, phone number, village. For each child: name, class and school.”",
  listening: "Listening… tap to stop",
  designing: "Making your form…",
  typeInstead: "Type instead",
  describePlaceholder: "Write which questions the form needs…",
  makeForm: "Make the form",
  libraryTitle: "My forms",
  libraryHint: "Make a form once. Use it in every workspace.",
  builtIn: "Ready-made forms",
  filledTimes: "filled {n} times",
  questionsCount: "{n} questions",
  noForms: "No forms yet. Speak, take a photo, or upload a file to make one.",
  manageForms: "My forms",
  saveForm: "Looks right — save form",
  savedEverywhere: "Saved. You can use it from Create in any workspace.",
  fromVoice: "Made by voice",
  fromPaper: "From paper",
  fromXlsShort: "From XLSForm",
  newForm: "Bring a new form",
  fromPhoto: "Photo or PDF of a paper form",
  fromPhotoHint: "Take a photo — we turn it into a voice form",
  fromXls: "ODK / Kobo form (XLSForm)",
  fromXlsHint: "Upload the .xlsx file",
  reading: "Reading your form…",
  readingHint: "This takes about 10–20 seconds.",
  waitingReview: "Waiting for your check",
  reviewTitle: "Check the form",
  reviewHintVoice: "We made these questions from what you said. Fix anything wrong, then save.",
  reviewHint: "We read these questions from your file. Fix anything wrong, then start using it.",
  formName: "Form name",
  section: "Section",
  repeats: "One per person / item",
  itemName: "Each one is called",
  question: "Question",
  required: "Must answer",
  removeQuestion: "Remove question",
  choices: "Choices",
  notesTitle: "What we noticed",
  publishStart: "Looks right — start filling",
  publishing: "Starting…",
  saving: "Saving…",
  deleteDraft: "Delete",
  confirmDelete: "Delete this imported form?",
  privacy: "Private: only yes/no is kept",
  yourForms: "Your forms",
  types: {
    text: "Words",
    integer: "Number",
    decimal: "Number with decimal",
    measurement: "Measurement",
    date: "Date",
    select: "Pick one",
    multiselect: "Pick many",
    boolean: "Yes / No",
    phone: "Phone number",
  },
};

const TE: ImportLabels = {
  speakForm: "ఫారంలో ఏమి అడగాలో చెప్పండి",
  speakFormHint: "నొక్కి మాట్లాడండి — ఫారం మేమే తయారు చేస్తాం",
  speakExample: "ఉదాహరణ: “పేరు, వయసు, ఫోన్ నంబర్, ఊరు. ప్రతి పిల్లవాడికి: పేరు, తరగతి, బడి.”",
  listening: "వింటున్నాం… ఆపడానికి నొక్కండి",
  designing: "మీ ఫారం తయారవుతోంది…",
  typeInstead: "టైప్ చేయండి",
  describePlaceholder: "ఫారంలో ఏ ప్రశ్నలు ఉండాలో రాయండి…",
  makeForm: "ఫారం తయారు చేయి",
  libraryTitle: "నా ఫారాలు",
  libraryHint: "ఒక్కసారి ఫారం తయారు చేయండి. ప్రతి వర్క్‌స్పేస్‌లో వాడండి.",
  builtIn: "సిద్ధంగా ఉన్న ఫారాలు",
  filledTimes: "{n} సార్లు నింపారు",
  questionsCount: "{n} ప్రశ్నలు",
  noForms: "ఇంకా ఫారాలు లేవు. మాట్లాడి, ఫోటో తీసి, లేదా ఫైల్ అప్‌లోడ్ చేసి తయారు చేయండి.",
  manageForms: "నా ఫారాలు",
  saveForm: "సరిగ్గా ఉంది — ఫారం సేవ్ చేయి",
  savedEverywhere: "సేవ్ అయింది. ఏ వర్క్‌స్పేస్‌లోనైనా ‘కొత్తది’ నుండి వాడవచ్చు.",
  fromVoice: "మాటతో తయారైంది",
  fromPaper: "కాగితం నుండి",
  fromXlsShort: "XLSForm నుండి",
  newForm: "కొత్త ఫారం తీసుకురండి",
  fromPhoto: "కాగితపు ఫారం ఫోటో లేదా PDF",
  fromPhotoHint: "ఫోటో తీయండి — దాన్ని వాయిస్ ఫారంగా మారుస్తాం",
  fromXls: "ODK / Kobo ఫారం (XLSForm)",
  fromXlsHint: ".xlsx ఫైల్ అప్‌లోడ్ చేయండి",
  reading: "మీ ఫారం చదువుతున్నాం…",
  readingHint: "దీనికి 10–20 సెకన్లు పడుతుంది.",
  waitingReview: "మీ తనిఖీ కోసం వేచి ఉంది",
  reviewTitle: "ఫారం సరిచూడండి",
  reviewHintVoice: "మీరు చెప్పినదాని నుండి ఈ ప్రశ్నలు తయారు చేశాము. తప్పులు సరిచేసి, సేవ్ చేయండి.",
  reviewHint: "ఈ ప్రశ్నలు మీ ఫైల్ నుండి చదివాము. తప్పులు సరిచేసి, వాడటం మొదలుపెట్టండి.",
  formName: "ఫారం పేరు",
  section: "విభాగం",
  repeats: "ఒక్కో వ్యక్తికి / వస్తువుకు ఒకటి",
  itemName: "ఒక్కదాన్ని ఏమంటారు",
  question: "ప్రశ్న",
  required: "తప్పనిసరి",
  removeQuestion: "ప్రశ్న తీసివేయి",
  choices: "ఎంపికలు",
  notesTitle: "మేము గమనించినవి",
  publishStart: "సరిగ్గా ఉంది — నింపడం మొదలుపెట్టు",
  publishing: "మొదలవుతోంది…",
  saving: "సేవ్ అవుతోంది…",
  deleteDraft: "తొలగించు",
  confirmDelete: "ఈ ఫారం తొలగించాలా?",
  privacy: "గోప్యం: అవును/కాదు మాత్రమే ఉంచుతాం",
  yourForms: "మీ ఫారాలు",
  types: {
    text: "పదాలు",
    integer: "సంఖ్య",
    decimal: "దశాంశ సంఖ్య",
    measurement: "కొలత",
    date: "తేదీ",
    select: "ఒకటి ఎంచుకోండి",
    multiselect: "చాలా ఎంచుకోండి",
    boolean: "అవును / కాదు",
    phone: "ఫోన్ నంబర్",
  },
};

const HI: ImportLabels = {
  speakForm: "बताइए फ़ॉर्म में क्या पूछना है",
  speakFormHint: "दबाकर बोलिए — फ़ॉर्म हम बना देंगे",
  speakExample: "उदाहरण: “नाम, उम्र, फ़ोन नंबर, गाँव. हर बच्चे के लिए: नाम, कक्षा और स्कूल.”",
  listening: "सुन रहे हैं… रोकने के लिए दबाएँ",
  designing: "आपका फ़ॉर्म बन रहा है…",
  typeInstead: "टाइप करें",
  describePlaceholder: "लिखिए फ़ॉर्म में कौन से सवाल चाहिए…",
  makeForm: "फ़ॉर्म बनाएँ",
  libraryTitle: "मेरे फ़ॉर्म",
  libraryHint: "एक बार फ़ॉर्म बनाइए. हर वर्कस्पेस में इस्तेमाल कीजिए.",
  builtIn: "तैयार फ़ॉर्म",
  filledTimes: "{n} बार भरा गया",
  questionsCount: "{n} सवाल",
  noForms: "अभी कोई फ़ॉर्म नहीं. बोलकर, फ़ोटो लेकर या फ़ाइल डालकर बनाइए.",
  manageForms: "मेरे फ़ॉर्म",
  saveForm: "सही है — फ़ॉर्म सेव करें",
  savedEverywhere: "सेव हो गया. किसी भी वर्कस्पेस में ‘नया’ से इस्तेमाल करें.",
  fromVoice: "बोलकर बना",
  fromPaper: "काग़ज़ से",
  fromXlsShort: "XLSForm से",
  newForm: "नया फ़ॉर्म लाएँ",
  fromPhoto: "काग़ज़ी फ़ॉर्म की फ़ोटो या PDF",
  fromPhotoHint: "फ़ोटो लें — हम इसे आवाज़ वाला फ़ॉर्म बना देंगे",
  fromXls: "ODK / Kobo फ़ॉर्म (XLSForm)",
  fromXlsHint: ".xlsx फ़ाइल अपलोड करें",
  reading: "आपका फ़ॉर्म पढ़ रहे हैं…",
  readingHint: "इसमें 10–20 सेकंड लगते हैं।",
  waitingReview: "आपकी जाँच बाकी है",
  reviewTitle: "फ़ॉर्म जाँचें",
  reviewHintVoice: "आपकी बात से ये सवाल बनाए गए हैं. गलती ठीक करें, फिर सेव करें.",
  reviewHint: "ये सवाल आपकी फ़ाइल से पढ़े गए हैं। गलती ठीक करें, फिर इस्तेमाल शुरू करें।",
  formName: "फ़ॉर्म का नाम",
  section: "भाग",
  repeats: "हर व्यक्ति / चीज़ के लिए एक",
  itemName: "हर एक को कहते हैं",
  question: "सवाल",
  required: "ज़रूरी",
  removeQuestion: "सवाल हटाएँ",
  choices: "विकल्प",
  notesTitle: "हमने क्या देखा",
  publishStart: "सही है — भरना शुरू करें",
  publishing: "शुरू हो रहा है…",
  saving: "सेव हो रहा है…",
  deleteDraft: "हटाएँ",
  confirmDelete: "यह फ़ॉर्म हटाएँ?",
  privacy: "निजी: सिर्फ़ हाँ/नहीं रखा जाता है",
  yourForms: "आपके फ़ॉर्म",
  types: {
    text: "शब्द",
    integer: "संख्या",
    decimal: "दशमलव संख्या",
    measurement: "नाप",
    date: "तारीख़",
    select: "एक चुनें",
    multiselect: "कई चुनें",
    boolean: "हाँ / नहीं",
    phone: "फ़ोन नंबर",
  },
};

const BY_LANGUAGE: Record<string, ImportLabels> = { en: EN, te: TE, hi: HI };

export function getImportLabels(languageCode: string | null | undefined): ImportLabels {
  return BY_LANGUAGE[(languageCode ?? "en").toLowerCase()] ?? EN;
}
