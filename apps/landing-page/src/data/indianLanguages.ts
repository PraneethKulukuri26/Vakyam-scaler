export interface IndianLanguageDemo {
  id: string;
  scriptName: string;
  englishName: string;
  region: string;
  spokenText: string;
  translatedText: string;
  customerNative: string;
  customerEnglish: string;
  cityNative: string;
  cityEnglish: string;
  itemsLabel: string;
  greetingSample: string;
  greetingTranslation: string;
}

export const INDIAN_LANGUAGE_DEMOS: IndianLanguageDemo[] = [
  {
    id: "te",
    scriptName: "తెలుగు",
    englishName: "Telugu",
    region: "Telangana & Andhra Pradesh",
    spokenText:
      "మాదాపూర్ హైదరాబాద్ — కళ్యాణ్ స్టోర్‌కు పది లీటర్ల పాలు, రెండు కిలోల బెల్లం ఆర్డర్ నమోదు చేయండి.",
    translatedText:
      "Madhapur, Hyderabad — record order for Kalyan Store: 10 L milk and 2 kg jaggery.",
    customerNative: "కళ్యాణ్ స్టోర్",
    customerEnglish: "Kalyan Store",
    cityNative: "హైదరాబాద్",
    cityEnglish: "Hyderabad",
    itemsLabel: "10 L Milk · 2 kg Jaggery",
    greetingSample: "హైదరాబాద్ బ్రాంచ్ కోసం కొత్త కస్టమర్ అనన్య వివరాలను నమోదు చేయండి.",
    greetingTranslation: "Register new customer Ananya for the Hyderabad branch.",
  },
  {
    id: "hi",
    scriptName: "हिन्दी",
    englishName: "Hindi",
    region: "Northern & Central India",
    spokenText:
      "जयपुर के शर्मा ऑटो गराज — आगे के ब्रेक पैड बदलकर इंजन ऑयल चेक करना है।",
    translatedText:
      "Sharma Auto Garage, Jaipur — replace front brake pads and check engine oil.",
    customerNative: "शर्मा गराज",
    customerEnglish: "Sharma Garage",
    cityNative: "जयपुर",
    cityEnglish: "Jaipur",
    itemsLabel: "Brake pads · Engine oil",
    greetingSample: "जयपुर से नए ग्राहक राहुल मेहता का विवरण दर्ज करें।",
    greetingTranslation: "Record new customer Rahul Mehta from Jaipur.",
  },
  {
    id: "ta",
    scriptName: "தமிழ்",
    englishName: "Tamil",
    region: "Tamil Nadu & Puducherry",
    spokenText:
      "அடையாறு சென்னை — அனிதாவுக்கு இரண்டு நாள் காய்ச்சல், நாளை மறுபரிசோதனை.",
    translatedText:
      "Adyar, Chennai — Anitha has mild fever for two days; schedule check-up tomorrow.",
    customerNative: "அனிதா",
    customerEnglish: "Anitha",
    cityNative: "சென்னை",
    cityEnglish: "Chennai",
    itemsLabel: "Clinic · Follow-up",
    greetingSample: "சென்னை கிளைக்காக புதிய வாடிக்கையாளர் கார்த்திக் விவரத்தை பதிவு செய்.",
    greetingTranslation: "Register new customer Karthik for the Chennai branch.",
  },
  {
    id: "kn",
    scriptName: "ಕನ್ನಡ",
    englishName: "Kannada",
    region: "Karnataka",
    spokenText:
      "ಇಂದಿರಾನಗರ ಬೆಂಗಳೂರು — ಹತ್ತನೇ ತರಗತಿ ವಿಜ್ಞಾನ ಲ್ಯಾಬ್ ಹಾಜರಾತಿ ಪೂರ್ಣಗೊಂಡಿದೆ.",
    translatedText:
      "Indiranagar, Bengaluru — Grade 10 science lab attendance logged cleanly.",
    customerNative: "ವಿಜ್ಞಾನ ಲ್ಯಾಬ್",
    customerEnglish: "Science Lab",
    cityNative: "ಬೆಂಗಳೂರು",
    cityEnglish: "Bengaluru",
    itemsLabel: "Grade 10 · Logged",
    greetingSample: "ಬೆಂಗಳೂರು ಶಾಖೆಗಾಗಿ ದೀಪಾ ಅವರ ವಿವರಗಳನ್ನು ಸೇರಿಸಿ.",
    greetingTranslation: "Add details for Deepa for the Bengaluru branch.",
  },
  {
    id: "ml",
    scriptName: "മലയാളം",
    englishName: "Malayalam",
    region: "Kerala",
    spokenText:
      "എറണാകുളം കൊച്ചി — അഞ്ച് കിലോ ഏലയ്ക്കയും മൂന്ന് കിലോ കുരുമുളകും പാക്ക് ചെയ്യുക.",
    translatedText:
      "Ernakulam, Kochi — pack 5 kg green cardamom and 3 kg black pepper for dispatch.",
    customerNative: "മലബാർ സ്പൈസ്",
    customerEnglish: "Malabar Spice",
    cityNative: "കൊച്ചി",
    cityEnglish: "Kochi",
    itemsLabel: "5 kg Cardamom · 3 kg Pepper",
    greetingSample: "കൊച്ചി ശാഖയിലേക്കുള്ള പുതിയ ഓർഡർ വിവരങ്ങൾ ചേർക്കുക.",
    greetingTranslation: "Add new order information for the Kochi branch.",
  },
  {
    id: "mr",
    scriptName: "मराठी",
    englishName: "Marathi",
    region: "Maharashtra",
    spokenText:
      "कोथरूड पुणे — ग्राहकाची दोन वर्षांची सर्व्हिस आणि एसी फिल्टर साफसफाई पूर्ण.",
    translatedText:
      "Kothrud, Pune — periodic vehicle service and AC filter cleaning completed.",
    customerNative: "पवार मोटर्स",
    customerEnglish: "Pawar Motors",
    cityNative: "पुणे",
    cityEnglish: "Pune",
    itemsLabel: "AC Filter · Full service",
    greetingSample: "पुणे शाखेसाठी नवीन ग्राहक रोहन यांची नोंद करा.",
    greetingTranslation: "Create record for new customer Rohan for the Pune branch.",
  },
  {
    id: "bn",
    scriptName: "বাংলা",
    englishName: "Bengali",
    region: "West Bengal",
    spokenText:
      "সল্টলেক কলকাতা — ক্লায়েন্ট মিটিং শেষ, কাল সকালে রিপোর্ট পাঠাতে হবে।",
    translatedText:
      "Salt Lake, Kolkata — client review done; send morning summary report tomorrow.",
    customerNative: "দাস ট্রেডার্স",
    customerEnglish: "Das Traders",
    cityNative: "কলকাতা",
    cityEnglish: "Kolkata",
    itemsLabel: "Client Report · 9 AM",
    greetingSample: "কলকাতা অফিসের নতুন গ্রাহক অমিতের তথ্য যোগ করুন।",
    greetingTranslation: "Add details for new customer Amit for the Kolkata office.",
  },
  {
    id: "gu",
    scriptName: "ગુજરાતી",
    englishName: "Gujarati",
    region: "Gujarat",
    spokenText:
      "નવરંગપુરા અમદાવાદ — વીસ મીટર કોટન કાપડ અને સિલાઈ ઓર્ડર તૈયાર છે.",
    translatedText:
      "Navrangpura, Ahmedabad — 20 m cotton fabric and stitching order ready.",
    customerNative: "પટેલ ટેક્સટાઇલ",
    customerEnglish: "Patel Textiles",
    cityNative: "અમદાવાદ",
    cityEnglish: "Ahmedabad",
    itemsLabel: "20 m Cotton · Ready",
    greetingSample: "અમદાવાદ શાખા માટે નવા ગ્રાહક મીરાની વિગતો ઉમેરો.",
    greetingTranslation: "Save details for new customer Meera for the Ahmedabad branch.",
  },
  {
    id: "pa",
    scriptName: "ਪੰਜਾਬੀ",
    englishName: "Punjabi",
    region: "Punjab",
    spokenText:
      "ਸਰਾਭਾ ਨਗਰ ਲੁਧਿਆਣਾ — ਟਰੈਕਟਰ ਦੀ ਸਰਵਿਸ ਤੇ ਨਵਾਂ ਫਿਲਟਰ ਫਿੱਟ ਕਰ ਦਿੱਤਾ ਹੈ।",
    translatedText:
      "Sarabha Nagar, Ludhiana — tractor servicing done and new oil filter installed.",
    customerNative: "ਗਿੱਲ ਵਰਕਸ਼ਾਪ",
    customerEnglish: "Gill Workshop",
    cityNative: "ਲੁਧਿਆਣਾ",
    cityEnglish: "Ludhiana",
    itemsLabel: "Tractor · Filter change",
    greetingSample: "ਲੁਧਿਆਣਾ ਬ੍ਰਾਂਚ ਲਈ ਨਵੇਂ ਗਾਹਕ ਹਰਪ੍ਰੀਤ ਦੀ ਜਾਣਕਾਰੀ ਦਰਜ ਕਰੋ।",
    greetingTranslation: "Enter details for new customer Harpreet for Ludhiana branch.",
  },
  {
    id: "en-in",
    scriptName: "Hinglish / Mix",
    englishName: "Code-mixed",
    region: "Pan-India everyday speech",
    spokenText:
      "Banjara Hills Hyderabad — do cup filter coffee aur char masala dosa parcel ready karo.",
    translatedText:
      "Banjara Hills, Hyderabad — prepare takeaway parcel: 2 filter coffees, 4 masala dosas.",
    customerNative: "Parcel #14",
    customerEnglish: "Takeaway",
    cityNative: "Hyderabad",
    cityEnglish: "Hyderabad",
    itemsLabel: "2 Coffee · 4 Dosa",
    greetingSample: "Hyderabad Banjara Hills branch mein naya member account save kar do.",
    greetingTranslation: "Save new member account in Hyderabad Banjara Hills branch.",
  },
];
