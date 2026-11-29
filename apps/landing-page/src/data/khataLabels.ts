/** Labels for the voice credit book (udhaar khata). */
export interface KhataLabels {
  title: string;
  hint: string;
  toReceive: string;
  advance: string;
  owes: string;
  hasAdvance: string;
  settled: string;
  todayGiven: string;
  todayReceived: string;
  people: string;
  overdue: string;
  speak: string;
  speakHint: string;
  example: string;
  listening: string;
  working: string;
  typeInstead: string;
  typePlaceholder: string;
  send: string;
  search: string;
  noCustomers: string;
  credit: string;
  payment: string;
  gotPayment: string;
  giveCredit: string;
  amount: string;
  itemsOptional: string;
  save: string;
  remind: string;
  copy: string;
  copied: string;
  phone: string;
  addPhone: string;
  undo: string;
  undone: string;
  newCustomer: string;
  balanceNow: string;
  corrected: string;
  removed: string;
  phoneSaved: string;
  youSaid: string;
  edited: string;
  deleteEntry: string;
  deleteCustomer: string;
  confirmDeleteCustomer: string;
  history: string;
  daysAgo: string;
  today: string;
  answer: string;
  nothingChanged: string;
  failed: string;
  voiceBusy: string;
  open: string;
  pickOne: string;
  customersTab: string;
  logTab: string;
  yesterday: string;
  itemsTaken: string;
  noEntriesDay: string;
  entriesCount: string;
  shareDetails: string;
  statement: string;
  totalDue: string;
  openingBalance: string;
  periodAll: string;
  periodMonth: string;
  periodWeek: string;
  dateTime: string;
  details: string;
  shareImage: string;
  sharePdf: string;
  shareWhatsapp: string;
  ackLink: string;
  ackLinkHint: string;
  createLink: string;
  copyLink: string;
  sendLink: string;
  stopLink: string;
  confirmStopLink: string;
  openedTimes: string;
  notOpened: string;
  linkMessage: string;
  publicTitle: string;
  publicHint: string;
  linkUnavailable: string;
  updatedAt: string;
}

const EN: KhataLabels = {
  title: "Credit book",
  hint: "Udhaar khata by voice",
  toReceive: "To receive",
  advance: "Advance held",
  owes: "owes",
  hasAdvance: "advance",
  settled: "settled",
  todayGiven: "Given on credit today",
  todayReceived: "Received today",
  people: "people",
  overdue: "30+ days",
  speak: "Speak",
  speakHint: "Say who took what, or who paid",
  example: "Example: “Ramesh rice 120 on credit, Lakshmi paid 500”",
  listening: "Listening… tap to stop",
  working: "Writing it down…",
  typeInstead: "Type instead",
  typePlaceholder: "Ramesh 120 udhaar…",
  send: "Write it",
  search: "Search customer",
  noCustomers: "No customers yet. Tap Speak and say who took what on credit.",
  credit: "Credit",
  payment: "Paid",
  gotPayment: "Money received",
  giveCredit: "Give on credit",
  amount: "Amount (₹)",
  itemsOptional: "Items (optional)",
  save: "Save",
  remind: "Send reminder",
  copy: "Copy",
  copied: "Copied",
  phone: "Phone",
  addPhone: "Add phone number",
  undo: "Undo",
  undone: "Undone",
  newCustomer: "new customer",
  balanceNow: "balance",
  corrected: "corrected",
  removed: "removed",
  phoneSaved: "phone saved",
  youSaid: "You said",
  edited: "edited",
  deleteEntry: "Remove entry",
  deleteCustomer: "Delete customer",
  confirmDeleteCustomer: "Delete this customer and all their entries?",
  history: "History",
  daysAgo: "{n} days ago",
  today: "Today",
  answer: "Answer",
  nothingChanged: "Nothing was written.",
  failed: "Could not do that. Please try again.",
  voiceBusy: "The voice service is busy and could not hear that. Please speak again, or type instead.",
  open: "Open credit book",
  pickOne: "Choose one",
  customersTab: "Customers",
  logTab: "Day log",
  yesterday: "Yesterday",
  itemsTaken: "Items given on credit",
  noEntriesDay: "Nothing was written on this day.",
  entriesCount: "{n} entries · {c} customers",
  shareDetails: "Share details",
  statement: "Account statement",
  totalDue: "Total due",
  openingBalance: "Opening balance",
  periodAll: "All",
  periodMonth: "This month",
  periodWeek: "Last 7 days",
  dateTime: "Date & time",
  details: "Details",
  shareImage: "Image",
  sharePdf: "PDF",
  shareWhatsapp: "WhatsApp text",
  ackLink: "Customer link",
  ackLinkHint: "The customer can open this link any time to see their own account. No login needed.",
  createLink: "Create link",
  copyLink: "Copy link",
  sendLink: "Send link",
  stopLink: "Stop link",
  confirmStopLink: "Stop this link? The customer will not be able to open it any more.",
  openedTimes: "Opened {n} times",
  notOpened: "Not opened yet",
  linkMessage: "Hello {name}, you can see your account at {shop} here: {url}",
  publicTitle: "Your account",
  publicHint: "This is your account at {shop}. It updates automatically.",
  linkUnavailable: "This link is not available. Please ask the shop for a new link.",
  updatedAt: "Updated",
};

const TE: KhataLabels = {
  title: "ఖాతా పుస్తకం",
  hint: "మాటతో అప్పు ఖాతా",
  toReceive: "రావాల్సింది",
  advance: "అడ్వాన్స్",
  owes: "బాకీ",
  hasAdvance: "అడ్వాన్స్",
  settled: "సరిపోయింది",
  todayGiven: "ఈరోజు అప్పు ఇచ్చింది",
  todayReceived: "ఈరోజు వచ్చింది",
  people: "మంది",
  overdue: "30+ రోజులు",
  speak: "మాట్లాడండి",
  speakHint: "ఎవరు ఏమి తీసుకున్నారో, ఎవరు కట్టారో చెప్పండి",
  example: "ఉదాహరణ: “రమేష్ బియ్యం 120 అప్పు, లక్ష్మి 500 కట్టింది”",
  listening: "వింటున్నాం… ఆపడానికి నొక్కండి",
  working: "రాస్తున్నాం…",
  typeInstead: "టైప్ చేయండి",
  typePlaceholder: "రమేష్ 120 అప్పు…",
  send: "రాయి",
  search: "కస్టమర్‌ను వెతకండి",
  noCustomers: "ఇంకా కస్టమర్లు లేరు. ‘మాట్లాడండి’ నొక్కి ఎవరు అప్పు తీసుకున్నారో చెప్పండి.",
  credit: "అప్పు",
  payment: "కట్టారు",
  gotPayment: "డబ్బు వచ్చింది",
  giveCredit: "అప్పు రాయి",
  amount: "మొత్తం (₹)",
  itemsOptional: "సరుకులు (ఐచ్ఛికం)",
  save: "సేవ్",
  remind: "గుర్తు చేయి",
  copy: "కాపీ",
  copied: "కాపీ అయింది",
  phone: "ఫోన్",
  addPhone: "ఫోన్ నంబర్ చేర్చండి",
  undo: "వెనక్కి",
  undone: "వెనక్కి తీసుకున్నాం",
  newCustomer: "కొత్త కస్టమర్",
  balanceNow: "బాకీ",
  corrected: "సరిచేశాం",
  removed: "తీసేశాం",
  phoneSaved: "ఫోన్ సేవ్ అయింది",
  youSaid: "మీరు చెప్పింది",
  edited: "మార్చారు",
  deleteEntry: "ఎంట్రీ తీసేయి",
  deleteCustomer: "కస్టమర్‌ను తొలగించు",
  confirmDeleteCustomer: "ఈ కస్టమర్‌ను, వారి ఎంట్రీలన్నీ తొలగించాలా?",
  history: "చరిత్ర",
  daysAgo: "{n} రోజుల క్రితం",
  today: "ఈరోజు",
  answer: "జవాబు",
  nothingChanged: "ఏమీ రాయలేదు.",
  failed: "అది కాలేదు. మళ్ళీ ప్రయత్నించండి.",
  voiceBusy: "వాయిస్ సేవ బిజీగా ఉంది, మీ మాట వినలేకపోయాం. మళ్ళీ చెప్పండి లేదా టైప్ చేయండి.",
  open: "ఖాతా పుస్తకం తెరవండి",
  pickOne: "ఒకటి ఎంచుకోండి",
  customersTab: "కస్టమర్లు",
  logTab: "రోజు లాగ్",
  yesterday: "నిన్న",
  itemsTaken: "అప్పుగా ఇచ్చిన సరుకులు",
  noEntriesDay: "ఈ రోజు ఏమీ రాయలేదు.",
  entriesCount: "{n} ఎంట్రీలు · {c} మంది",
  shareDetails: "వివరాలు పంపు",
  statement: "ఖాతా వివరాలు",
  totalDue: "మొత్తం బాకీ",
  openingBalance: "ముందు బాకీ",
  periodAll: "అన్నీ",
  periodMonth: "ఈ నెల",
  periodWeek: "గత 7 రోజులు",
  dateTime: "తేదీ, సమయం",
  details: "వివరాలు",
  shareImage: "ఫోటో",
  sharePdf: "PDF",
  shareWhatsapp: "WhatsApp మెసేజ్",
  ackLink: "కస్టమర్ లింక్",
  ackLinkHint: "ఈ లింక్‌తో కస్టమర్ ఎప్పుడైనా తన ఖాతా చూడవచ్చు. లాగిన్ అవసరం లేదు.",
  createLink: "లింక్ తయారు చేయి",
  copyLink: "లింక్ కాపీ",
  sendLink: "లింక్ పంపు",
  stopLink: "లింక్ ఆపు",
  confirmStopLink: "ఈ లింక్ ఆపాలా? కస్టమర్ ఇక దీన్ని తెరవలేరు.",
  openedTimes: "{n} సార్లు తెరిచారు",
  notOpened: "ఇంకా తెరవలేదు",
  linkMessage: "నమస్తే {name} గారు, {shop} లో మీ ఖాతా ఇక్కడ చూడండి: {url}",
  publicTitle: "మీ ఖాతా",
  publicHint: "ఇది {shop} లో మీ ఖాతా. ఇది తనంతట తానే అప్‌డేట్ అవుతుంది.",
  linkUnavailable: "ఈ లింక్ అందుబాటులో లేదు. షాప్‌ను కొత్త లింక్ అడగండి.",
  updatedAt: "అప్‌డేట్",
};

const HI: KhataLabels = {
  title: "उधार खाता",
  hint: "बोलकर उधार खाता",
  toReceive: "लेने हैं",
  advance: "एडवांस",
  owes: "बकाया",
  hasAdvance: "एडवांस",
  settled: "हिसाब बराबर",
  todayGiven: "आज उधार दिया",
  todayReceived: "आज मिला",
  people: "लोग",
  overdue: "30+ दिन",
  speak: "बोलिए",
  speakHint: "बताइए किसने क्या लिया, या किसने पैसे दिए",
  example: "उदाहरण: “रमेश चावल 120 उधार, सुनीता ने 500 दिए”",
  listening: "सुन रहे हैं… रोकने के लिए दबाएँ",
  working: "लिख रहे हैं…",
  typeInstead: "टाइप करें",
  typePlaceholder: "रमेश 120 उधार…",
  send: "लिखो",
  search: "ग्राहक खोजें",
  noCustomers: "अभी कोई ग्राहक नहीं. ‘बोलिए’ दबाकर बताइए किसने उधार लिया.",
  credit: "उधार",
  payment: "दिए",
  gotPayment: "पैसे मिले",
  giveCredit: "उधार लिखें",
  amount: "रकम (₹)",
  itemsOptional: "सामान (वैकल्पिक)",
  save: "सेव",
  remind: "याद दिलाएँ",
  copy: "कॉपी",
  copied: "कॉपी हुआ",
  phone: "फ़ोन",
  addPhone: "फ़ोन नंबर जोड़ें",
  undo: "वापस लें",
  undone: "वापस लिया",
  newCustomer: "नया ग्राहक",
  balanceNow: "बकाया",
  corrected: "ठीक किया",
  removed: "हटाया",
  phoneSaved: "फ़ोन सेव हुआ",
  youSaid: "आपने कहा",
  edited: "बदला गया",
  deleteEntry: "एंट्री हटाएँ",
  deleteCustomer: "ग्राहक हटाएँ",
  confirmDeleteCustomer: "यह ग्राहक और उनकी सारी एंट्री हटाएँ?",
  history: "हिसाब",
  daysAgo: "{n} दिन पहले",
  today: "आज",
  answer: "जवाब",
  nothingChanged: "कुछ नहीं लिखा गया.",
  failed: "नहीं हो पाया. फिर से कोशिश करें.",
  voiceBusy: "आवाज़ सेवा व्यस्त है, आपकी बात सुनाई नहीं दी. फिर से बोलें या टाइप करें.",
  open: "उधार खाता खोलें",
  pickOne: "एक चुनें",
  customersTab: "ग्राहक",
  logTab: "दिन का हिसाब",
  yesterday: "कल",
  itemsTaken: "उधार में दिया सामान",
  noEntriesDay: "इस दिन कुछ नहीं लिखा गया.",
  entriesCount: "{n} एंट्री · {c} ग्राहक",
  shareDetails: "हिसाब भेजें",
  statement: "खाते का हिसाब",
  totalDue: "कुल बकाया",
  openingBalance: "पिछला बकाया",
  periodAll: "सब",
  periodMonth: "इस महीने",
  periodWeek: "पिछले 7 दिन",
  dateTime: "तारीख, समय",
  details: "विवरण",
  shareImage: "फ़ोटो",
  sharePdf: "PDF",
  shareWhatsapp: "WhatsApp मैसेज",
  ackLink: "ग्राहक लिंक",
  ackLinkHint: "इस लिंक से ग्राहक कभी भी अपना खाता देख सकते हैं. लॉगिन की ज़रूरत नहीं.",
  createLink: "लिंक बनाएँ",
  copyLink: "लिंक कॉपी",
  sendLink: "लिंक भेजें",
  stopLink: "लिंक बंद करें",
  confirmStopLink: "यह लिंक बंद करें? ग्राहक इसे फिर नहीं खोल पाएँगे.",
  openedTimes: "{n} बार खोला गया",
  notOpened: "अभी नहीं खोला",
  linkMessage: "नमस्ते {name} जी, {shop} में आपका खाता यहाँ देखें: {url}",
  publicTitle: "आपका खाता",
  publicHint: "यह {shop} में आपका खाता है. यह अपने आप अपडेट होता है.",
  linkUnavailable: "यह लिंक उपलब्ध नहीं है. दुकान से नया लिंक माँगें.",
  updatedAt: "अपडेट",
};

const BY_LANGUAGE: Record<string, KhataLabels> = { en: EN, te: TE, hi: HI };

export function getKhataLabels(languageCode: string | null | undefined): KhataLabels {
  return BY_LANGUAGE[(languageCode ?? "en").toLowerCase()] ?? EN;
}

/** ₹ with Indian digit grouping (1,24,500). */
export function rupees(paise: number): string {
  const value = Math.abs(paise) / 100;
  const text = value.toLocaleString("en-IN", { maximumFractionDigits: value % 1 ? 2 : 0 });
  return `${paise < 0 ? "-" : ""}₹${text}`;
}

/** "బియ్యం 2 kg ₹120" for one item. */
export function itemLine(item: { name: string; quantity: string | null; unit: string | null; price_paise: number | null }): string {
  const amount = [item.quantity, item.unit].filter(Boolean).join(" ");
  const price = item.price_paise ? ` · ${rupees(item.price_paise)}` : "";
  return `${item.name}${amount ? ` ${amount}` : ""}${price}`;
}
