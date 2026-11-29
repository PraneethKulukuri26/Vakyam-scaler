/**
 * Short, plain-language workspace UI labels in the user's onboarding language.
 * Languages without a translation fall back to English.
 */

export interface WorkspaceLabels {
  speak: string;
  create: string;
  whatToCreate: string;
  list: string;
  listHint: string;
  survey: string;
  comingSoon: string;
  tapToSpeak: string;
  tapToStop: string;
  typeInstead: string;
  today: string;
  yesterday: string;
  created: string;
  updated: string;
  typed: string;
  needsAnswer: string;
  noChange: string;
  failed: string;
  emptyTitle: string;
  emptyBody: string;
  speakToUpdate: string;
  working: string;
  saved: string;
  done: string;
  items: string;
  newList: string;
  delete: string;
  cancel: string;
  deleteList: string;
  deleteEntry: string;
  pin: string;
  unpin: string;
  pinned: string;
  createdAt: string;
  updatedAt: string;
  answerPlaceholder: string;
  send: string;
  skip: string;
  listening: string;
  answerRequired: string;
  share: string;
  shareImage: string;
  sharePdf: string;
  shareText: string;
  copyText: string;
  copied: string;
  preparing: string;
  shopping: string;
  bought: string;
  speakToTick: string;
  itemsLeft: string;
  finish: string;
  keepShopping: string;
  allBought: string;
  orderAgain: string;
  orderAgainHint: string;
  form: string;
  formHint: string;
  filledOf: string;
  dontKnow: string;
  addItem: string;
  removeItem: string;
  submitForm: string;
  submitted: string;
  undo: string;
  exportCsv: string;
  youSaid: string;
  tagInferred: string;
  tagUnknown: string;
  tagDeclined: string;
  tagApprox: string;
  tagConflict: string;
  mustFix: string;
  submitAnyway: string;
  warnings: string;
  save: string;
  questionsTitle: string;
  required: string;
  chooseForm: string;
  formSpeak: string;
}

const EN: WorkspaceLabels = {
  speak: "Speak",
  create: "Create",
  whatToCreate: "What do you want to create?",
  list: "List",
  listHint: "Shopping, stock, to-do",
  survey: "Survey form",
  comingSoon: "Coming soon",
  tapToSpeak: "Tap and speak",
  tapToStop: "Tap to stop",
  typeInstead: "Type instead",
  today: "Today",
  yesterday: "Yesterday",
  created: "New list",
  updated: "List updated",
  typed: "List typed in",
  needsAnswer: "Needs your answer",
  noChange: "Nothing to change",
  failed: "Couldn't understand. Try again.",
  emptyTitle: "Start by speaking",
  emptyBody: "Tap Speak and say your items, like “2 kg rice, 1 litre oil”.",
  speakToUpdate: "Speak to update this list",
  working: "Understanding your voice…",
  saved: "Saved",
  done: "Done",
  items: "items",
  newList: "New list",
  delete: "Delete",
  cancel: "Cancel",
  deleteList: "Delete this list?",
  deleteEntry: "Remove this from the timeline?",
  pin: "Pin to top",
  unpin: "Unpin",
  pinned: "Pinned",
  createdAt: "Created",
  updatedAt: "Updated",
  answerPlaceholder: "Type or speak your answer",
  send: "Send",
  skip: "Skip",
  listening: "Listening… tap to stop",
  answerRequired: "Answer the question first",
  share: "Share",
  shareImage: "Image",
  sharePdf: "PDF",
  shareText: "Send as text",
  copyText: "Copy text",
  copied: "Copied",
  preparing: "Preparing…",
  shopping: "Shopping mode",
  bought: "bought",
  speakToTick: "Say what you bought",
  itemsLeft: "still to buy",
  finish: "Finish",
  keepShopping: "Keep shopping",
  allBought: "Everything bought",
  orderAgain: "Order again",
  orderAgainHint: "Copy this list, then speak any changes",
  form: "Form",
  formHint: "Survey, measurements, records",
  filledOf: "filled",
  dontKnow: "Don't know",
  addItem: "Add",
  removeItem: "Remove",
  submitForm: "Submit",
  submitted: "Submitted",
  undo: "Undo",
  exportCsv: "Excel (CSV)",
  youSaid: "You said",
  tagInferred: "guessed",
  tagUnknown: "don't know",
  tagDeclined: "refused",
  tagApprox: "about",
  tagConflict: "check",
  mustFix: "Fix these before submitting",
  submitAnyway: "Submit anyway",
  warnings: "Some answers look unusual",
  save: "Save",
  questionsTitle: "Questions",
  required: "required",
  chooseForm: "Which form?",
  formSpeak: "Tell me about it",
};

const TE: WorkspaceLabels = {
  speak: "మాట్లాడండి",
  create: "కొత్తది",
  whatToCreate: "ఏమి తయారు చేయాలి?",
  list: "జాబితా",
  listHint: "సరుకులు, స్టాక్, పనులు",
  survey: "సర్వే ఫారం",
  comingSoon: "త్వరలో",
  tapToSpeak: "నొక్కి మాట్లాడండి",
  tapToStop: "ఆపడానికి నొక్కండి",
  typeInstead: "టైప్ చేయండి",
  today: "ఈరోజు",
  yesterday: "నిన్న",
  created: "కొత్త జాబితా",
  updated: "జాబితా మార్చబడింది",
  typed: "టైప్ చేసిన జాబితా",
  needsAnswer: "మీ సమాధానం కావాలి",
  noChange: "మార్పులు లేవు",
  failed: "అర్థం కాలేదు. మళ్ళీ ప్రయత్నించండి.",
  emptyTitle: "మాట్లాడి ప్రారంభించండి",
  emptyBody: "మాట్లాడండి నొక్కి మీ సరుకులు చెప్పండి, ఉదా: “2 కేజీ బియ్యం, 1 లీటర్ నూనె”.",
  speakToUpdate: "మాట్లాడి ఈ జాబితా మార్చండి",
  working: "మీ మాట అర్థం చేసుకుంటోంది…",
  saved: "సేవ్ అయింది",
  done: "పూర్తి",
  items: "వస్తువులు",
  newList: "కొత్త జాబితా",
  delete: "తొలగించు",
  cancel: "వద్దు",
  deleteList: "ఈ జాబితాను తొలగించాలా?",
  deleteEntry: "దీన్ని తొలగించాలా?",
  pin: "పైన పిన్ చేయి",
  unpin: "పిన్ తీసివేయి",
  pinned: "పిన్ చేసినవి",
  createdAt: "సృష్టించారు",
  updatedAt: "మార్చారు",
  answerPlaceholder: "మీ సమాధానం టైప్ చేయండి లేదా చెప్పండి",
  send: "పంపండి",
  skip: "వదిలేయండి",
  listening: "వింటోంది… ఆపడానికి నొక్కండి",
  answerRequired: "ముందు ప్రశ్నకు సమాధానం ఇవ్వండి",
  share: "షేర్ చేయండి",
  shareImage: "ఫోటో",
  sharePdf: "PDF",
  shareText: "టెక్స్ట్‌గా పంపండి",
  copyText: "కాపీ చేయండి",
  copied: "కాపీ అయింది",
  preparing: "తయారవుతోంది…",
  shopping: "షాపింగ్",
  bought: "తీసుకున్నవి",
  speakToTick: "తీసుకున్నవి చెప్పండి",
  itemsLeft: "ఇంకా తీసుకోవాలి",
  finish: "పూర్తయింది",
  keepShopping: "ఇంకా కొనండి",
  allBought: "అన్నీ తీసుకున్నారు",
  orderAgain: "మళ్ళీ ఆర్డర్",
  orderAgainHint: "ఈ జాబితాను కాపీ చేసి, మార్పులు చెప్పండి",
  form: "ఫారం",
  formHint: "సర్వే, కొలతలు, రికార్డులు",
  filledOf: "నింపారు",
  dontKnow: "తెలియదు",
  addItem: "జోడించు",
  removeItem: "తీసేయి",
  submitForm: "సమర్పించు",
  submitted: "సమర్పించారు",
  undo: "వెనక్కి",
  exportCsv: "Excel (CSV)",
  youSaid: "మీరు చెప్పింది",
  tagInferred: "ఊహించింది",
  tagUnknown: "తెలియదు",
  tagDeclined: "చెప్పలేదు",
  tagApprox: "సుమారు",
  tagConflict: "సరిచూడండి",
  mustFix: "సమర్పించే ముందు ఇవి సరిచేయండి",
  submitAnyway: "అయినా సమర్పించు",
  warnings: "కొన్ని సమాధానాలు అసాధారణంగా ఉన్నాయి",
  save: "సేవ్",
  questionsTitle: "ప్రశ్నలు",
  required: "తప్పనిసరి",
  chooseForm: "ఏ ఫారం?",
  formSpeak: "దీని గురించి చెప్పండి",
};

const HI: WorkspaceLabels = {
  speak: "बोलिए",
  create: "नया बनाएं",
  whatToCreate: "क्या बनाना है?",
  list: "सूची",
  listHint: "सामान, स्टॉक, काम",
  survey: "सर्वे फ़ॉर्म",
  comingSoon: "जल्द आ रहा है",
  tapToSpeak: "दबाकर बोलिए",
  tapToStop: "रोकने के लिए दबाएं",
  typeInstead: "टाइप करें",
  today: "आज",
  yesterday: "कल",
  created: "नई सूची",
  updated: "सूची बदली गई",
  typed: "टाइप की गई सूची",
  needsAnswer: "आपका जवाब चाहिए",
  noChange: "कोई बदलाव नहीं",
  failed: "समझ नहीं आया। फिर से कोशिश करें।",
  emptyTitle: "बोलकर शुरू करें",
  emptyBody: "बोलिए दबाएं और अपना सामान बताएं, जैसे “2 किलो चावल, 1 लीटर तेल”।",
  speakToUpdate: "बोलकर यह सूची बदलें",
  working: "आपकी आवाज़ समझी जा रही है…",
  saved: "सेव हो गया",
  done: "हो गया",
  items: "चीज़ें",
  newList: "नई सूची",
  delete: "हटाएं",
  cancel: "रहने दें",
  deleteList: "यह सूची हटाएं?",
  deleteEntry: "इसे हटाएं?",
  pin: "ऊपर पिन करें",
  unpin: "पिन हटाएं",
  pinned: "पिन किए गए",
  createdAt: "बनाई",
  updatedAt: "बदली",
  answerPlaceholder: "अपना जवाब लिखें या बोलें",
  send: "भेजें",
  skip: "छोड़ें",
  listening: "सुन रहा है… रोकने के लिए दबाएं",
  answerRequired: "पहले सवाल का जवाब दें",
  share: "शेयर करें",
  shareImage: "फ़ोटो",
  sharePdf: "PDF",
  shareText: "टेक्स्ट में भेजें",
  copyText: "कॉपी करें",
  copied: "कॉपी हो गया",
  preparing: "तैयार हो रहा है…",
  shopping: "खरीदारी",
  bought: "ले लिया",
  speakToTick: "जो ले लिया वो बोलें",
  itemsLeft: "अभी लेना बाकी",
  finish: "पूरा हुआ",
  keepShopping: "खरीदारी जारी रखें",
  allBought: "सब ले लिया",
  orderAgain: "फिर से मंगाएं",
  orderAgainHint: "इस सूची की कॉपी बनाएं, फिर बदलाव बोलें",
  form: "फ़ॉर्म",
  formHint: "सर्वे, नाप, रिकॉर्ड",
  filledOf: "भरे गए",
  dontKnow: "पता नहीं",
  addItem: "जोड़ें",
  removeItem: "हटाएं",
  submitForm: "जमा करें",
  submitted: "जमा हो गया",
  undo: "वापस",
  exportCsv: "Excel (CSV)",
  youSaid: "आपने कहा",
  tagInferred: "अनुमान",
  tagUnknown: "पता नहीं",
  tagDeclined: "बताने से मना",
  tagApprox: "लगभग",
  tagConflict: "जाँचें",
  mustFix: "जमा करने से पहले इन्हें ठीक करें",
  submitAnyway: "फिर भी जमा करें",
  warnings: "कुछ जवाब असामान्य लग रहे हैं",
  save: "सेव",
  questionsTitle: "सवाल",
  required: "ज़रूरी",
  chooseForm: "कौन सा फ़ॉर्म?",
  formSpeak: "इसके बारे में बताइए",
};

const TA: WorkspaceLabels = {
  speak: "பேசுங்கள்",
  create: "புதியது",
  whatToCreate: "என்ன உருவாக்க வேண்டும்?",
  list: "பட்டியல்",
  listHint: "மளிகை, சரக்கு, வேலைகள்",
  survey: "கணக்கெடுப்பு படிவம்",
  comingSoon: "விரைவில்",
  tapToSpeak: "தொட்டு பேசுங்கள்",
  tapToStop: "நிறுத்த தொடவும்",
  typeInstead: "தட்டச்சு செய்யுங்கள்",
  today: "இன்று",
  yesterday: "நேற்று",
  created: "புதிய பட்டியல்",
  updated: "பட்டியல் மாற்றப்பட்டது",
  typed: "தட்டச்சு செய்த பட்டியல்",
  needsAnswer: "உங்கள் பதில் தேவை",
  noChange: "மாற்றம் இல்லை",
  failed: "புரியவில்லை. மீண்டும் முயற்சிக்கவும்.",
  emptyTitle: "பேசி தொடங்குங்கள்",
  emptyBody: "பேசுங்கள் பொத்தானை அழுத்தி பொருட்களைச் சொல்லுங்கள், எ.கா. “2 கிலோ அரிசி, 1 லிட்டர் எண்ணெய்”.",
  speakToUpdate: "பேசி இந்த பட்டியலை மாற்றுங்கள்",
  working: "உங்கள் குரலைப் புரிந்துகொள்கிறது…",
  saved: "சேமிக்கப்பட்டது",
  done: "முடிந்தது",
  items: "பொருட்கள்",
  newList: "புதிய பட்டியல்",
  delete: "நீக்கு",
  cancel: "வேண்டாம்",
  deleteList: "இந்த பட்டியலை நீக்கவா?",
  deleteEntry: "இதை நீக்கவா?",
  pin: "மேலே பின் செய்",
  unpin: "பின் நீக்கு",
  pinned: "பின் செய்தவை",
  createdAt: "உருவாக்கியது",
  updatedAt: "மாற்றியது",
  answerPlaceholder: "உங்கள் பதிலை தட்டச்சு செய்யுங்கள் அல்லது சொல்லுங்கள்",
  send: "அனுப்பு",
  skip: "தவிர்",
  listening: "கேட்கிறது… நிறுத்த தொடவும்",
  answerRequired: "முதலில் கேள்விக்கு பதில் சொல்லுங்கள்",
  share: "பகிர்",
  shareImage: "படம்",
  sharePdf: "PDF",
  shareText: "உரையாக அனுப்பு",
  copyText: "நகலெடு",
  copied: "நகலெடுக்கப்பட்டது",
  preparing: "தயாராகிறது…",
  shopping: "ஷாப்பிங்",
  bought: "வாங்கியது",
  speakToTick: "வாங்கியதைச் சொல்லுங்கள்",
  itemsLeft: "இன்னும் வாங்க வேண்டும்",
  finish: "முடி",
  keepShopping: "தொடர்ந்து வாங்கு",
  allBought: "எல்லாம் வாங்கியாச்சு",
  orderAgain: "மீண்டும் ஆர்டர்",
  orderAgainHint: "இந்த பட்டியலை நகலெடுத்து, மாற்றங்களைச் சொல்லுங்கள்",
  form: "படிவம்",
  formHint: "கணக்கெடுப்பு, அளவுகள், பதிவுகள்",
  filledOf: "நிரப்பப்பட்டது",
  dontKnow: "தெரியாது",
  addItem: "சேர்",
  removeItem: "நீக்கு",
  submitForm: "சமர்ப்பி",
  submitted: "சமர்ப்பிக்கப்பட்டது",
  undo: "திரும்பப் பெறு",
  exportCsv: "Excel (CSV)",
  youSaid: "நீங்கள் சொன்னது",
  tagInferred: "ஊகம்",
  tagUnknown: "தெரியாது",
  tagDeclined: "மறுத்தார்",
  tagApprox: "சுமார்",
  tagConflict: "சரிபார்",
  mustFix: "சமர்ப்பிக்கும் முன் இவற்றைச் சரிசெய்யுங்கள்",
  submitAnyway: "இருந்தாலும் சமர்ப்பி",
  warnings: "சில பதில்கள் வழக்கத்திற்கு மாறாக உள்ளன",
  save: "சேமி",
  questionsTitle: "கேள்விகள்",
  required: "கட்டாயம்",
  chooseForm: "எந்த படிவம்?",
  formSpeak: "இதைப் பற்றிச் சொல்லுங்கள்",
};

const KN: WorkspaceLabels = {
  speak: "ಮಾತನಾಡಿ",
  create: "ಹೊಸದು",
  whatToCreate: "ಏನನ್ನು ರಚಿಸಬೇಕು?",
  list: "ಪಟ್ಟಿ",
  listHint: "ದಿನಸಿ, ಸ್ಟಾಕ್, ಕೆಲಸಗಳು",
  survey: "ಸಮೀಕ್ಷೆ ಫಾರ್ಮ್",
  comingSoon: "ಶೀಘ್ರದಲ್ಲೇ",
  tapToSpeak: "ಒತ್ತಿ ಮಾತನಾಡಿ",
  tapToStop: "ನಿಲ್ಲಿಸಲು ಒತ್ತಿ",
  typeInstead: "ಟೈಪ್ ಮಾಡಿ",
  today: "ಇಂದು",
  yesterday: "ನಿನ್ನೆ",
  created: "ಹೊಸ ಪಟ್ಟಿ",
  updated: "ಪಟ್ಟಿ ಬದಲಾಯಿಸಲಾಗಿದೆ",
  typed: "ಟೈಪ್ ಮಾಡಿದ ಪಟ್ಟಿ",
  needsAnswer: "ನಿಮ್ಮ ಉತ್ತರ ಬೇಕು",
  noChange: "ಯಾವುದೇ ಬದಲಾವಣೆ ಇಲ್ಲ",
  failed: "ಅರ್ಥವಾಗಲಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
  emptyTitle: "ಮಾತನಾಡಿ ಪ್ರಾರಂಭಿಸಿ",
  emptyBody: "ಮಾತನಾಡಿ ಒತ್ತಿ ನಿಮ್ಮ ವಸ್ತುಗಳನ್ನು ಹೇಳಿ, ಉದಾ: “2 ಕೆಜಿ ಅಕ್ಕಿ, 1 ಲೀಟರ್ ಎಣ್ಣೆ”.",
  speakToUpdate: "ಮಾತನಾಡಿ ಈ ಪಟ್ಟಿಯನ್ನು ಬದಲಿಸಿ",
  working: "ನಿಮ್ಮ ಧ್ವನಿಯನ್ನು ಅರ್ಥಮಾಡಿಕೊಳ್ಳುತ್ತಿದೆ…",
  saved: "ಉಳಿಸಲಾಗಿದೆ",
  done: "ಮುಗಿದಿದೆ",
  items: "ವಸ್ತುಗಳು",
  newList: "ಹೊಸ ಪಟ್ಟಿ",
  delete: "ಅಳಿಸಿ",
  cancel: "ಬೇಡ",
  deleteList: "ಈ ಪಟ್ಟಿಯನ್ನು ಅಳಿಸಬೇಕೆ?",
  deleteEntry: "ಇದನ್ನು ಅಳಿಸಬೇಕೆ?",
  pin: "ಮೇಲೆ ಪಿನ್ ಮಾಡಿ",
  unpin: "ಪಿನ್ ತೆಗೆಯಿರಿ",
  pinned: "ಪಿನ್ ಮಾಡಿದವು",
  createdAt: "ರಚಿಸಲಾಗಿದೆ",
  updatedAt: "ಬದಲಾಯಿಸಲಾಗಿದೆ",
  answerPlaceholder: "ನಿಮ್ಮ ಉತ್ತರವನ್ನು ಟೈಪ್ ಮಾಡಿ ಅಥವಾ ಹೇಳಿ",
  send: "ಕಳುಹಿಸಿ",
  skip: "ಬಿಟ್ಟುಬಿಡಿ",
  listening: "ಕೇಳುತ್ತಿದೆ… ನಿಲ್ಲಿಸಲು ಒತ್ತಿ",
  answerRequired: "ಮೊದಲು ಪ್ರಶ್ನೆಗೆ ಉತ್ತರಿಸಿ",
  share: "ಹಂಚಿಕೊಳ್ಳಿ",
  shareImage: "ಚಿತ್ರ",
  sharePdf: "PDF",
  shareText: "ಪಠ್ಯವಾಗಿ ಕಳುಹಿಸಿ",
  copyText: "ನಕಲಿಸಿ",
  copied: "ನಕಲಿಸಲಾಗಿದೆ",
  preparing: "ಸಿದ್ಧವಾಗುತ್ತಿದೆ…",
  shopping: "ಶಾಪಿಂಗ್",
  bought: "ಖರೀದಿಸಿದ್ದು",
  speakToTick: "ಖರೀದಿಸಿದ್ದನ್ನು ಹೇಳಿ",
  itemsLeft: "ಇನ್ನೂ ಖರೀದಿಸಬೇಕು",
  finish: "ಮುಗಿಸಿ",
  keepShopping: "ಶಾಪಿಂಗ್ ಮುಂದುವರಿಸಿ",
  allBought: "ಎಲ್ಲವೂ ಖರೀದಿಸಲಾಗಿದೆ",
  orderAgain: "ಮತ್ತೆ ಆರ್ಡರ್",
  orderAgainHint: "ಈ ಪಟ್ಟಿಯನ್ನು ನಕಲಿಸಿ, ಬದಲಾವಣೆಗಳನ್ನು ಹೇಳಿ",
  form: "ಫಾರ್ಮ್",
  formHint: "ಸಮೀಕ್ಷೆ, ಅಳತೆಗಳು, ದಾಖಲೆಗಳು",
  filledOf: "ಭರ್ತಿಯಾಗಿದೆ",
  dontKnow: "ಗೊತ್ತಿಲ್ಲ",
  addItem: "ಸೇರಿಸಿ",
  removeItem: "ತೆಗೆದುಹಾಕಿ",
  submitForm: "ಸಲ್ಲಿಸಿ",
  submitted: "ಸಲ್ಲಿಸಲಾಗಿದೆ",
  undo: "ಹಿಂದಕ್ಕೆ",
  exportCsv: "Excel (CSV)",
  youSaid: "ನೀವು ಹೇಳಿದ್ದು",
  tagInferred: "ಊಹೆ",
  tagUnknown: "ಗೊತ್ತಿಲ್ಲ",
  tagDeclined: "ನಿರಾಕರಿಸಿದರು",
  tagApprox: "ಸುಮಾರು",
  tagConflict: "ಪರಿಶೀಲಿಸಿ",
  mustFix: "ಸಲ್ಲಿಸುವ ಮೊದಲು ಇವುಗಳನ್ನು ಸರಿಪಡಿಸಿ",
  submitAnyway: "ಆದರೂ ಸಲ್ಲಿಸಿ",
  warnings: "ಕೆಲವು ಉತ್ತರಗಳು ಅಸಾಮಾನ್ಯವಾಗಿವೆ",
  save: "ಉಳಿಸಿ",
  questionsTitle: "ಪ್ರಶ್ನೆಗಳು",
  required: "ಕಡ್ಡಾಯ",
  chooseForm: "ಯಾವ ಫಾರ್ಮ್?",
  formSpeak: "ಇದರ ಬಗ್ಗೆ ಹೇಳಿ",
};

const ML: WorkspaceLabels = {
  speak: "സംസാരിക്കൂ",
  create: "പുതിയത്",
  whatToCreate: "എന്താണ് ഉണ്ടാക്കേണ്ടത്?",
  list: "ലിസ്റ്റ്",
  listHint: "പലചരക്ക്, സ്റ്റോക്ക്, ജോലികൾ",
  survey: "സർവേ ഫോം",
  comingSoon: "ഉടൻ വരുന്നു",
  tapToSpeak: "അമർത്തി സംസാരിക്കൂ",
  tapToStop: "നിർത്താൻ അമർത്തുക",
  typeInstead: "ടൈപ്പ് ചെയ്യുക",
  today: "ഇന്ന്",
  yesterday: "ഇന്നലെ",
  created: "പുതിയ ലിസ്റ്റ്",
  updated: "ലിസ്റ്റ് മാറ്റി",
  typed: "ടൈപ്പ് ചെയ്ത ലിസ്റ്റ്",
  needsAnswer: "നിങ്ങളുടെ മറുപടി വേണം",
  noChange: "മാറ്റങ്ങളൊന്നുമില്ല",
  failed: "മനസ്സിലായില്ല. വീണ്ടും ശ്രമിക്കൂ.",
  emptyTitle: "സംസാരിച്ച് തുടങ്ങൂ",
  emptyBody: "സംസാരിക്കൂ അമർത്തി സാധനങ്ങൾ പറയൂ, ഉദാ: “2 കിലോ അരി, 1 ലിറ്റർ എണ്ണ”.",
  speakToUpdate: "സംസാരിച്ച് ഈ ലിസ്റ്റ് മാറ്റൂ",
  working: "നിങ്ങളുടെ ശബ്ദം മനസ്സിലാക്കുന്നു…",
  saved: "സേവ് ചെയ്തു",
  done: "കഴിഞ്ഞു",
  items: "സാധനങ്ങൾ",
  newList: "പുതിയ ലിസ്റ്റ്",
  delete: "ഇല്ലാതാക്കുക",
  cancel: "വേണ്ട",
  deleteList: "ഈ ലിസ്റ്റ് ഇല്ലാതാക്കണോ?",
  deleteEntry: "ഇത് ഇല്ലാതാക്കണോ?",
  pin: "മുകളിൽ പിൻ ചെയ്യുക",
  unpin: "പിൻ മാറ്റുക",
  pinned: "പിൻ ചെയ്തവ",
  createdAt: "ഉണ്ടാക്കി",
  updatedAt: "മാറ്റി",
  answerPlaceholder: "നിങ്ങളുടെ മറുപടി ടൈപ്പ് ചെയ്യുക അല്ലെങ്കിൽ പറയുക",
  send: "അയയ്ക്കുക",
  skip: "ഒഴിവാക്കുക",
  listening: "കേൾക്കുന്നു… നിർത്താൻ അമർത്തുക",
  answerRequired: "ആദ്യം ചോദ്യത്തിന് മറുപടി നൽകുക",
  share: "ഷെയർ ചെയ്യുക",
  shareImage: "ചിത്രം",
  sharePdf: "PDF",
  shareText: "ടെക്സ്റ്റായി അയയ്ക്കുക",
  copyText: "പകർത്തുക",
  copied: "പകർത്തി",
  preparing: "തയ്യാറാക്കുന്നു…",
  shopping: "ഷോപ്പിംഗ്",
  bought: "വാങ്ങിയത്",
  speakToTick: "വാങ്ങിയത് പറയൂ",
  itemsLeft: "ഇനിയും വാങ്ങാനുണ്ട്",
  finish: "പൂർത്തിയാക്കുക",
  keepShopping: "ഷോപ്പിംഗ് തുടരുക",
  allBought: "എല്ലാം വാങ്ങി",
  orderAgain: "വീണ്ടും ഓർഡർ",
  orderAgainHint: "ഈ ലിസ്റ്റ് പകർത്തി, മാറ്റങ്ങൾ പറയൂ",
  form: "ഫോം",
  formHint: "സർവേ, അളവുകൾ, രേഖകൾ",
  filledOf: "പൂരിപ്പിച്ചു",
  dontKnow: "അറിയില്ല",
  addItem: "ചേർക്കുക",
  removeItem: "നീക്കുക",
  submitForm: "സമർപ്പിക്കുക",
  submitted: "സമർപ്പിച്ചു",
  undo: "പഴയപടി",
  exportCsv: "Excel (CSV)",
  youSaid: "നിങ്ങൾ പറഞ്ഞത്",
  tagInferred: "ഊഹം",
  tagUnknown: "അറിയില്ല",
  tagDeclined: "പറഞ്ഞില്ല",
  tagApprox: "ഏകദേശം",
  tagConflict: "പരിശോധിക്കുക",
  mustFix: "സമർപ്പിക്കും മുമ്പ് ഇവ ശരിയാക്കുക",
  submitAnyway: "എന്നിട്ടും സമർപ്പിക്കുക",
  warnings: "ചില ഉത്തരങ്ങൾ അസാധാരണമായി തോന്നുന്നു",
  save: "സേവ്",
  questionsTitle: "ചോദ്യങ്ങൾ",
  required: "നിർബന്ധം",
  chooseForm: "ഏത് ഫോം?",
  formSpeak: "ഇതിനെക്കുറിച്ച് പറയൂ",
};

const BY_LANGUAGE: Record<string, WorkspaceLabels> = {
  en: EN,
  te: TE,
  hi: HI,
  ta: TA,
  kn: KN,
  ml: ML,
};

export interface LocalizedLabels {
  /** Labels in the user's language (English when no translation exists). */
  t: WorkspaceLabels;
  /** English labels, shown as a small secondary line when `isNative` is true. */
  en: WorkspaceLabels;
  /** True when `t` is a non-English translation. */
  isNative: boolean;
  /** BCP-47 locale for date/time formatting. */
  locale: string;
}

export function getWorkspaceLabels(languageCode: string | null | undefined): LocalizedLabels {
  const code = (languageCode ?? "en").toLowerCase();
  const t = BY_LANGUAGE[code] ?? EN;
  return {
    t,
    en: EN,
    isNative: t !== EN,
    locale: t === EN ? "en-IN" : `${code}-IN`,
  };
}
