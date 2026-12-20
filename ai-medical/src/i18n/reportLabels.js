export const REPORT_STRINGS = {
  en: {
    analysisComplete: "Analysis Complete",
    formatProcessedSummary: (pages, tests, meds, diagrams) =>
      `${pages} page(s) processed • ${tests} tests • ${meds} medicines • ${diagrams} diagrams`,
    fullReportAndChat: "Full Report & Chat",
    detectedType: "Detected Type",
    languageTile: "Language",
    pagesTile: "Pages",
    formatPageCount: (count) => `${count} page(s)`,
    clarityScore: "Clarity Score",
    importantLabel: "Important:",
    safetyVerificationLabel: "Safety & Verification Notice:",
    verifiedDisclaimer:
      "Informational assistance only. Does not diagnose diseases, prescribe medicines, or alter medication dosages. Verify unclear details with a qualified healthcare professional.",
    noSummaryReturned: "No summary returned.",
    explanationLanguage: "Explanation Language",
    translating: "Translating...",
    translateSafely: "Translate Safely",
    visitOverviewTitle: "Prescription & Visit Overview",
    patientName: "Patient Name",
    doctorClinic: "Doctor & Clinic",
    visitDate: "Visit Date",
    healthReasonSymptoms: "Health Reason / Symptoms",
    advisedTestsTitle: (count) => `Tests Recommended to Get Done (${count})`,
    measuredVitalsTitle: (count) => `Measured Vitals & Test Values (${count})`,
    unclearAskDoctor: "Unclear — Ask doctor",
    refLabel: "Ref:",
    medicinesScheduleTitle: (count) => `Your Medicines Schedule (${count})`,
    usedForContains: "Used for / Contains:",
    medicineNameUnclear: "Medicine Name Unclear — Verify Paper",
    howMuchDose: "How Much (Dose)",
    whenToTake: "When to Take",
    howManyDays: "How Many Days",
    confirmWithDoctor: "Confirm with doctor",
    askDoctorOrPharmacist: "Ask doctor or pharmacist",
    asAdvisedByDoctor: "As advised by doctor",
    specialNote: "Special Note:",
    unclearHandwritingPrefix: "Unclear handwriting — Pass 1 read:",
    vsPass2Read: "vs Pass 2 read:",
    showingFirstPart1: (shown, total) => `Showing first ${shown} of ${total} medicines. Click `,
    showingFirstPart2: (total) => ` above to view all ${total}.`,
    diagramsTitle: (count) => `Visual Diagrams & Redrawn Schematics (${count})`,
    pageBadge: (page) => `Page ${page}`,
    aiRedrawnCaption: "AI Redrawn Clarity Sketch (Educational Only)",
    connectionsLabel: "Connections:",
    askQuestionsTitle: "Ask Questions About This Document",
    groundedOnlyBadge: "Grounded Only • No Diagnosis",
    chatSafetySubtext:
      "Responses are strictly grounded in extracted fields. Requests for medical diagnosis, prescriptions, or dosage changes are automatically refused.",
    quickPrompts: [
      "Summarize this document in simple words",
      "Which values or medicines need verification?",
      "List all visible tests or labels",
    ],
    groundedIn: "Grounded in:",
    chatPlaceholder: "Ask about a test value, medicine spelling, or unit...",
    checking: "Checking...",
    askButton: "Ask",
    documentTypes: {
      prescription: "Prescription",
      lab_report: "Lab Report",
      mixed: "Mixed Document",
      unknown: "Medical Document",
    },
    rangeLabels: {
      within_report_range: "Normal (Within Range)",
      below_report_range: "Low (Below Range)",
      above_report_range: "High (Above Range)",
      range_not_provided: "Recorded Value",
      invalid_range: "Check Printed Range",
      unknown: "Needs Verification",
    },
    agreementBadges: {
      mismatch: "Check Spelling",
      matched: "Matched",
      verify: "Verify",
    },
    medicineForms: {
      injection: "Injection",
      tablet: "Tablet",
      capsule: "Capsule",
      syrup: "Syrup / Liquid",
      drops: "Drops",
      topical: "Topical",
      medicine: "Medicine",
    },
    timing: {
      askDoctor: "Ask doctor or pharmacist",
      routeIM: " (via muscle injection)",
      routeIV: " (via IV injection)",
      statSingle: (route, freq) => `Right away — Single dose${route}${freq ? ` (${freq})` : ""}`,
      beforeBreakfast: (freq) => `Before breakfast${freq ? ` (${freq})` : ""}`,
      beforeMeals: (freq) => `Before meals${freq ? ` (${freq})` : ""}`,
      afterMeals: (freq) => `After meals${freq ? ` (${freq})` : ""}`,
      onceDaily: (freq) => `Once a day (${freq})`,
      twiceDaily: (freq) => `Twice a day — Morning & Night (${freq})`,
      thriceDaily: (freq) => `3 times a day (${freq})`,
      bedtime: (freq) => `At bedtime (${freq})`,
      sos: (freq) => `Only when needed (${freq})`,
    },
  },

  bn: {
    analysisComplete: "বিশ্লেষণ সম্পন্ন হয়েছে",
    formatProcessedSummary: (pages, tests, meds, diagrams) =>
      `${pages}টি পৃষ্ঠা দেখা হয়েছে • ${tests}টি পরীক্ষা • ${meds}টি ওষুধ • ${diagrams}টি চিত্র`,
    fullReportAndChat: "সম্পূর্ণ রিপোর্ট ও প্রশ্নোত্তর",
    detectedType: "নথির ধরন",
    languageTile: "ভাষা",
    pagesTile: "পৃষ্ঠা",
    formatPageCount: (count) => `${count}টি পৃষ্ঠা`,
    clarityScore: "স্পষ্টতার মাত্রা",
    importantLabel: "গুরুত্বপূর্ণ:",
    safetyVerificationLabel: "সতর্কতা ও যাচাইকরণ বিজ্ঞপ্তি:",
    verifiedDisclaimer:
      "এটি শুধুমাত্র তথ্যমূলক সহায়তার জন্য। এটি কোনো রোগ নির্ণয় করে না, কোনো ওষুধের পরামর্শ দেয় না বা ওষুধের মাত্রা পরিবর্তন করে না। যেকোনো অস্পষ্ট তথ্য একজন যোগ্য চিকিৎসক বা ফার্মাসিস্টের সাথে যাচাই করুন।",
    noSummaryReturned: "কোনো সারসংক্ষেপ পাওয়া যায়নি।",
    explanationLanguage: "ব্যাখ্যার ভাষা",
    translating: "অনুবাদ করা হচ্ছে...",
    translateSafely: "নিরাপদ অনুবাদ করুন",
    visitOverviewTitle: "প্রেসক্রিপশন ও সাক্ষাতের সংক্ষিপ্ত বিবরণ",
    patientName: "রোগীর নাম",
    doctorClinic: "চিকিৎসক ও ক্লিনিক",
    visitDate: "তারিখ",
    healthReasonSymptoms: "স্বাস্থ্য সমস্যা / উপসর্গ",
    advisedTestsTitle: (count) => `করানোর জন্য প্রস্তাবিত পরীক্ষা (${count})`,
    measuredVitalsTitle: (count) => `পরিমাপ করা ভাইটালস ও পরীক্ষার মান (${count})`,
    unclearAskDoctor: "অস্পষ্ট — ডাক্তারকে জিজ্ঞাসা করুন",
    refLabel: "স্বাভাবিক সীমা:",
    medicinesScheduleTitle: (count) => `আপনার ওষুধ খাওয়ার সময়সূচী (${count})`,
    usedForContains: "যে কাজে ব্যবহৃত / উপাদান:",
    medicineNameUnclear: "ওষুধের নাম অস্পষ্ট — মূল কাগজ দেখে যাচাই করুন",
    howMuchDose: "কতটুকু (মাত্রা)",
    whenToTake: "কখন খাবেন",
    howManyDays: "কত দিন",
    confirmWithDoctor: "ডাক্তারের সাথে নিশ্চিত করুন",
    askDoctorOrPharmacist: "ডাক্তার বা ফার্মাসিস্টকে জিজ্ঞাসা করুন",
    asAdvisedByDoctor: "ডাক্তারের পরামর্শ অনুযায়ী",
    specialNote: "বিশেষ নির্দেশনা:",
    unclearHandwritingPrefix: "হাতের লেখা অস্পষ্ট — প্রথম পাঠ:",
    vsPass2Read: "এবং দ্বিতীয় পাঠ:",
    showingFirstPart1: (shown, total) =>
      `মোট ${total}টি ওষুধের মধ্যে প্রথম ${shown}টি দেখানো হচ্ছে। সব ${total}টি দেখতে উপরের `,
    showingFirstPart2: () => ` বোতামে ক্লিক করুন।`,
    diagramsTitle: (count) => `ডাক্তারের আঁকা চিত্র ও পরিষ্কার স্কেচ (${count})`,
    pageBadge: (page) => `পৃষ্ঠা ${page}`,
    aiRedrawnCaption: "AI দ্বারা পরিষ্কার করে আঁকা চিত্র (শুধুমাত্র বোঝার সুবিধার জন্য)",
    connectionsLabel: "সম্পর্ক / নির্দেশনা:",
    askQuestionsTitle: "এই নথি সম্পর্কে প্রশ্ন করুন",
    groundedOnlyBadge: "শুধুমাত্র নথির তথ্যের ওপর ভিত্তি করে • কোনো রোগ নির্ণয় নয়",
    chatSafetySubtext:
      "উত্তরগুলো কেবল আপনার আপলোড করা নথিতে থাকা তথ্যের ওপর ভিত্তি করে দেওয়া হয়। রোগ নির্ণয়, নতুন ওষুধ বা মাত্রা পরিবর্তনের অনুরোধ স্বয়ংক্রিয়ভাবে প্রত্যাখ্যান করা হয়।",
    quickPrompts: [
      "সহজ ভাষায় এই নথির সারসংক্ষেপ দিন",
      "কোন মান বা ওষুধ যাচাই করা প্রয়োজন?",
      "নথিতে থাকা সব পরীক্ষা ও লেবেলের তালিকা দিন",
    ],
    groundedIn: "নথির উৎস:",
    chatPlaceholder: "কোনো পরীক্ষার মান, ওষুধের বানান বা মাত্রা সম্পর্কে জিজ্ঞাসা করুন...",
    checking: "যাচাই করা হচ্ছে...",
    askButton: "জিজ্ঞাসা করুন",
    documentTypes: {
      prescription: "প্রেসক্রিপশন (ব্যবস্থাপত্র)",
      lab_report: "ল্যাব রিপোর্ট",
      mixed: "মিশ্র নথি",
      unknown: "চিকিৎসা নথি",
    },
    rangeLabels: {
      within_report_range: "স্বাভাবিক (সীমার মধ্যে)",
      below_report_range: "কম (সীমার নিচে)",
      above_report_range: "বেশি (সীমার উপরে)",
      range_not_provided: "নথিভুক্ত মান",
      invalid_range: "ছাপানো সীমা যাচাই করুন",
      unknown: "যাচাই প্রয়োজন",
    },
    agreementBadges: {
      mismatch: "বানান যাচাই করুন",
      matched: "নিশ্চিত পাঠ",
      verify: "যাচাই করুন",
    },
    medicineForms: {
      injection: "ইনজেকশন",
      tablet: "ট্যাবলেট",
      capsule: "ক্যাপসুল",
      syrup: "সিরাপ / তরল",
      drops: "ড্রপস",
      topical: "মলম / ক্রিম",
      medicine: "ওষুধ",
    },
    timing: {
      askDoctor: "ডাক্তার বা ফার্মাসিস্টকে জিজ্ঞাসা করুন",
      routeIM: " (পেশিতে ইনজেকশন)",
      routeIV: " (শিরায় ইনজেকশন)",
      statSingle: (route, freq) => `এখনই — এক ডোজ${route}${freq ? ` (${freq})` : ""}`,
      beforeBreakfast: (freq) => `সকালে নাস্তার আগে${freq ? ` (${freq})` : ""}`,
      beforeMeals: (freq) => `খাবারের আগে${freq ? ` (${freq})` : ""}`,
      afterMeals: (freq) => `খাবারের পর${freq ? ` (${freq})` : ""}`,
      onceDaily: (freq) => `দিনে ১ বার (${freq})`,
      twiceDaily: (freq) => `দিনে ২ বার — সকাল ও রাত (${freq})`,
      thriceDaily: (freq) => `দিনে ৩ বার (${freq})`,
      bedtime: (freq) => `রাতে ঘুমানোর আগে (${freq})`,
      sos: (freq) => `শুধুমাত্র প্রয়োজনে (${freq})`,
    },
  },

  hi: {
    analysisComplete: "विश्लेषण पूरा हुआ",
    formatProcessedSummary: (pages, tests, meds, diagrams) =>
      `${pages} पेज देखे गए • ${tests} जांच • ${meds} दवाएं • ${diagrams} चित्र`,
    fullReportAndChat: "पूरी रिपोर्ट और चैट",
    detectedType: "दस्तावेज़ का प्रकार",
    languageTile: "भाषा",
    pagesTile: "पेज",
    formatPageCount: (count) => `${count} पेज`,
    clarityScore: "स्पष्टता स्कोर",
    importantLabel: "महत्वपूर्ण:",
    safetyVerificationLabel: "सुरक्षा और सत्यापन सूचना:",
    verifiedDisclaimer:
      "यह केवल जानकारी के लिए सहायता है। यह न तो बीमारी का निदान करता है, न ही दवा लिखता है और न ही दवा की खुराक बदलता है। किसी भी अस्पष्ट विवरण की पुष्टि योग्य डॉक्टर या फार्मासिस्ट से करें।",
    noSummaryReturned: "कोई सारांश उपलब्ध नहीं है।",
    explanationLanguage: "व्याख्या की भाषा",
    translating: "अनुवाद हो रहा है...",
    translateSafely: "सुरक्षित अनुवाद करें",
    visitOverviewTitle: "पर्चे और विज़िट का सारांश",
    patientName: "रोगी का नाम",
    doctorClinic: "डॉक्टर और क्लिनिक",
    visitDate: "विज़िट की तारीख",
    healthReasonSymptoms: "स्वास्थ्य समस्या / लक्षण",
    advisedTestsTitle: (count) => `करवाने के लिए सुझाई गई जांच (${count})`,
    measuredVitalsTitle: (count) => `दर्ज वाइटल्स और जांच के मान (${count})`,
    unclearAskDoctor: "अस्पष्ट — डॉक्टर से पूछें",
    refLabel: "सामान्य सीमा:",
    medicinesScheduleTitle: (count) => `आपकी दवाओं का समय-सारिणी (${count})`,
    usedForContains: "उपयोग / मुख्य घटक:",
    medicineNameUnclear: "दवा का नाम अस्पष्ट — मूल पर्चा जांचें",
    howMuchDose: "कितनी मात्रा (खुराक)",
    whenToTake: "कब लें",
    howManyDays: "कितने दिन",
    confirmWithDoctor: "डॉक्टर से पुष्टि करें",
    askDoctorOrPharmacist: "डॉक्टर या फार्मासिस्ट से पूछें",
    asAdvisedByDoctor: "डॉक्टर की सलाह के अनुसार",
    specialNote: "विशेष निर्देश:",
    unclearHandwritingPrefix: "अस्पष्ट लिखावट — पहला पाठ:",
    vsPass2Read: "बनाम दूसरा पाठ:",
    showingFirstPart1: (shown, total) =>
      `कुल ${total} दवाओं में से पहली ${shown} दिख रही हैं। सभी ${total} देखने के लिए ऊपर `,
    showingFirstPart2: () => ` पर क्लिक करें।`,
    diagramsTitle: (count) => `चिकित्सा चित्र और स्पष्ट स्केच (${count})`,
    pageBadge: (page) => `पेज ${page}`,
    aiRedrawnCaption: "AI द्वारा स्पष्ट बनाया गया स्केच (केवल समझने के लिए)",
    connectionsLabel: "संबंध:",
    askQuestionsTitle: "इस दस्तावेज़ के बारे में सवाल पूछें",
    groundedOnlyBadge: "केवल दस्तावेज़ पर आधारित • कोई निदान नहीं",
    chatSafetySubtext:
      "उत्तर केवल आपके अपलोड किए गए दस्तावेज़ की जानकारी पर आधारित होते हैं। बीमारी के निदान, नई दवा या खुराक बदलने के अनुरोध स्वतः अस्वीकार कर दिए जाते हैं।",
    quickPrompts: [
      "इस दस्तावेज़ का सरल शब्दों में सारांश दें",
      "किन मानों या दवाओं की पुष्टि ज़रूरी है?",
      "सभी दिखने वाली जांच और लेबल की सूची दें",
    ],
    groundedIn: "आधार:",
    chatPlaceholder: "किसी जांच के मान, दवा की वर्तनी या मात्रा के बारे में पूछें...",
    checking: "जांचा जा रहा है...",
    askButton: "पूछें",
    documentTypes: {
      prescription: "पर्चा (प्रिस्क्रिप्शन)",
      lab_report: "लैब रिपोर्ट",
      mixed: "मिश्रित दस्तावेज़",
      unknown: "चिकित्सा दस्तावेज़",
    },
    rangeLabels: {
      within_report_range: "सामान्य (सीमा के भीतर)",
      below_report_range: "कम (सीमा से नीचे)",
      above_report_range: "अधिक (सीमा से ऊपर)",
      range_not_provided: "दर्ज मान",
      invalid_range: "प्रिंटेड सीमा जांचें",
      unknown: "सत्यापन आवश्यक",
    },
    agreementBadges: {
      mismatch: "वर्तनी जांचें",
      matched: "मिलान सही",
      verify: "जांचें",
    },
    medicineForms: {
      injection: "इंजेक्शन",
      tablet: "टैबलेट",
      capsule: "कैप्सूल",
      syrup: "सिरप / तरल",
      drops: "ड्रॉप्स",
      topical: "मलहम / क्रीम",
      medicine: "दवा",
    },
    timing: {
      askDoctor: "डॉक्टर या फार्मासिस्ट से पूछें",
      routeIM: " (मांसपेशी में इंजेक्शन)",
      routeIV: " (नस में इंजेक्शन)",
      statSingle: (route, freq) => `तुरंत — एक खुराक${route}${freq ? ` (${freq})` : ""}`,
      beforeBreakfast: (freq) => `नाश्ते से पहले${freq ? ` (${freq})` : ""}`,
      beforeMeals: (freq) => `भोजन से पहले${freq ? ` (${freq})` : ""}`,
      afterMeals: (freq) => `भोजन के बाद${freq ? ` (${freq})` : ""}`,
      onceDaily: (freq) => `दिन में 1 बार (${freq})`,
      twiceDaily: (freq) => `दिन में 2 बार — सुबह और रात (${freq})`,
      thriceDaily: (freq) => `दिन में 3 बार (${freq})`,
      bedtime: (freq) => `रात को सोने से पहले (${freq})`,
      sos: (freq) => `केवल ज़रूरत पड़ने पर (${freq})`,
    },
  },
};

export function normalizeReportLangCode(lang) {
  const raw = (lang || "en").trim().toLowerCase();
  if (!raw) return "en";
  if (raw.startsWith("bn") || raw.includes("bengali") || raw.includes("bangla")) return "bn";
  if (raw.startsWith("hi") || raw.includes("hindi")) return "hi";
  if (raw.startsWith("en") || raw.includes("english")) return "en";
  return raw;
}

export function getReportLabels(langCode) {
  const code = normalizeReportLangCode(langCode);
  return REPORT_STRINGS[code] || REPORT_STRINGS.en;
}

export function getMedicineFormLocalized(name = "", langCode = "en") {
  const forms = getReportLabels(langCode).medicineForms;
  const lower = name.trim().toLowerCase();
  if (/^inj\.?\b/.test(lower)) return forms.injection;
  if (/^tab\.?\b/.test(lower)) return forms.tablet;
  if (/^cap\.?\b/.test(lower)) return forms.capsule;
  if (/^(syp|syrup)\b/.test(lower)) return forms.syrup;
  if (/^drops?\b/.test(lower)) return forms.drops;
  if (/^(gel|cream|oint)\b/.test(lower)) return forms.topical;
  return forms.medicine;
}

export function formatTimingLocalized(frequency, instructions, langCode = "en") {
  const t = getReportLabels(langCode).timing;
  const freq = (frequency || "").trim();
  const compactFreq = freq.replace(/\s*[-–+]\s*/g, "-");
  const instr = (instructions || "").trim();
  const combined = `${freq} ${instr}`.toLowerCase();

  if (!freq && !instr) return t.askDoctor;
  if (/\bstat\b/.test(combined)) {
    const route = /\bi\/?m\b/.test(combined)
      ? t.routeIM
      : /\bi\/?v\b/.test(combined)
        ? t.routeIV
        : "";
    return t.statSingle(route, freq);
  }
  if (/\bbbf\b|\bbefore\s*breakfast\b/.test(combined)) {
    return t.beforeBreakfast(freq);
  }
  if (/\bb\/?f\b|\bac\b|\bbefore\s*food\b/.test(combined)) {
    return t.beforeMeals(freq);
  }
  if (/\ba\/?f\b|\bpc\b|\bafter\s*food\b/.test(combined)) {
    return t.afterMeals(freq);
  }
  if (/^(od|1-0-0|once daily)$/i.test(compactFreq)) return t.onceDaily(freq);
  if (/^(bd|bid|1-0-1|2-2|twice daily)$/i.test(compactFreq)) return t.twiceDaily(freq);
  if (/^(tds|tid|1-1-1|thrice daily)$/i.test(compactFreq)) return t.thriceDaily(freq);
  if (/^(hs|0-0-1)$/i.test(compactFreq)) return t.bedtime(freq);
  if (/\bsos\b/i.test(compactFreq)) return t.sos(freq);
  return freq || instr;
}
