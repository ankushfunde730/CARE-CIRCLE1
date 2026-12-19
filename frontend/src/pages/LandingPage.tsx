import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  KeyRound,
  Mic,
  PhoneCall,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { BrandLogo } from "@/components/shared/BrandLogo";
import { LanguageToggle } from "@/components/shared/LanguageToggle";

export function LandingPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const isHi = i18n.language === "hi";

  const features = [
    {
      icon: Sparkles,
      title: isHi ? "6-एजेंट AI समन्वय" : "Multi-Agent Care Intelligence",
      desc: isHi
        ? "LangGraph आधारित एजेंट्स जो चेक-इन, काम, अलर्ट और गोपनीयता पर असली नज़र रखते हैं।"
        : "Real LangGraph agents monitor check-ins, overdue tasks, follow-ups, privacy rules, and verification.",
    },
    {
      icon: KeyRound,
      title: isHi ? "ओटीपी से काम की पुष्टि" : "OTP-Verified Visits",
      desc: isHi
        ? "कोई पड़ोसी या देखभालकर्ता बिना बुजुर्ग के ओटीपी के काम को पूरा नहीं लिख सकता।"
        : "Neighbours cannot falsely mark tasks complete. Only the elderly resident's hashed OTP verifies completion.",
    },
    {
      icon: PhoneCall,
      title: isHi ? "आपातकालीन सहायता और 108" : "One-Tap Emergency Help",
      desc: isHi
        ? "एम्बुलेंस 108, परिवार, डॉक्टर और नागपुर के सत्यापित अस्पतालों तक सीधी पहुँच।"
        : "Instant confirmed access to Indian Ambulance 108, family contacts, registered doctor, and verified Nagpur hospitals.",
    },
    {
      icon: Mic,
      title: isHi ? "हिंदी व अंग्रेज़ी वॉइस सहायक" : "Bilingual Voice Assistant",
      desc: isHi
        ? "बड़े माइक बटन से बोलें — कोई जटिल टाइपिंग या मेनू नहीं।"
        : "Consent-based Hindi and English voice commands tailored for elderly accessibility with adjustable speech speed.",
    },
    {
      icon: CalendarDays,
      title: isHi ? "डॉक्टर अपॉइंटमेंट" : "Family Doctor Booking",
      desc: isHi
        ? "अपने डॉक्टर के पास उपलब्ध समय देखकर तुरंत अपॉइंटमेंट बुक करें।"
        : "View live available slots with Dr. Meera Deshmukh and confirm appointments with instant family updates.",
    },
    {
      icon: ShieldCheck,
      title: isHi ? "गोपनीयता और सहमति" : "Privacy & Consent Controls",
      desc: isHi
        ? "पड़ोसियों को निजी मेडिकल रिकॉर्ड कभी दिखाई नहीं देते; हर पहुँच रिकॉर्ड होती है।"
        : "Strict role-based access keeps private medical notes hidden from neighbours, backed by complete audit logs.",
    },
  ];

  const steps = [
    {
      n: "01",
      title: isHi ? "परिवार काम सौंपता है" : "Family assigns a visit or task",
      desc: isHi
        ? "बेटी अंजलि पड़ोसी को सुरक्षित जिम्मेदारी सौंपती हैं।"
        : "Anjali assigns a scheduled Neighbour visit or medication drop-off to an approved Neighbour.",
    },
    {
      n: "02",
      title: isHi ? "पड़ोसी Mark as Done दबाता है" : "Neighbour clicks Mark as Done",
      desc: isHi
        ? "काम होने के बाद पड़ोसी 'Mark as Done' दबाता है — काम सीधे पूरा नहीं होता।"
        : "After visiting, the Neighbour clicks 'Mark as Done'. The task moves to Pending Patient Verification.",
    },
    {
      n: "03",
      title: isHi ? "बुजुर्ग को ओटीपी मिलता है" : "Resident receives private OTP",
      desc: isHi
        ? "सिर्फ राजेश जी के फोन (डेमो इनबॉक्स) पर 6 अंकों का समय-सीमित कोड जाता है।"
        : "A hashed, expiring 6-digit OTP is delivered strictly to Mr Rajesh Rao's phone inbox — never to the Neighbour.",
    },
    {
      n: "04",
      title: isHi ? "सत्यापित पूरा और परिवार सूचित" : "Verified & family notified",
      desc: isHi
        ? "सही ओटीपी के बाद ही काम सत्यापित होता है और परिवार को सूचना मिलती है।"
        : "Only after valid OTP entry is the task marked Verified Completed and reported to the family overview.",
    },
  ];

  return (
    <div className="min-h-screen bg-[#F7F8F6] text-[#202B29]">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-[#E1E6E2]">
        <div className="max-w-7xl mx-auto px-4 sm:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <BrandLogo size={34} />
            <span className="font-bold text-lg tracking-tight text-[#174C43]">
              {t("brand")}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <LanguageToggle />
            <button
              onClick={() => navigate("/login")}
              className="hidden sm:inline-flex rounded-xl border border-[#D4DCD7] bg-white px-4 py-2 text-sm font-semibold text-[#174C43] hover:bg-[#E8F0EB]"
            >
              {t("nav.login")}
            </button>
            <button
              onClick={() => navigate("/login")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-4 py-2 text-sm font-semibold text-white hover:bg-[#103730]"
            >
              {t("nav.getStarted")}
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="max-w-7xl mx-auto px-4 sm:px-8 pt-14 pb-16 lg:pt-20 lg:pb-24">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-3.5 py-1.5 text-xs font-semibold text-[#174C43]">
              <Users className="w-3.5 h-3.5" />
              {isHi
                ? "नागपुर के लिए डेमो · स्वतंत्र बुजुर्गों के लिए बनाया गया"
                : "Built for Independent Seniors · Nagpur Demo Ready"}
            </div>
            <h1 className="text-4xl sm:text-5xl lg:text-[54px] font-extrabold tracking-tight text-[#202B29] leading-[1.1]">
              {t("tagline")}
            </h1>
            <p className="text-lg text-[#52605B] max-w-2xl leading-relaxed">
              {t("heroSubtitle")}
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                onClick={() => navigate("/login")}
                className="inline-flex items-center gap-2 rounded-xl bg-[#174C43] px-6 py-3.5 text-base font-semibold text-white hover:bg-[#103730] shadow-sm"
              >
                {isHi ? "लाइव डेमो खोलें" : "Explore Live Demo"}
                <ArrowRight className="w-4 h-4" />
              </button>
              <a
                href="#how-it-works"
                className="inline-flex items-center gap-2 rounded-xl border border-[#D4DCD7] bg-white px-6 py-3.5 text-base font-semibold text-[#202B29] hover:bg-[#E8F0EB]/60"
              >
                {isHi ? "यह कैसे काम करता है" : "How OTP Verification Works"}
              </a>
            </div>
          </div>

          {/* Clean Product Preview Card */}
          <div className="lg:col-span-5">
            <div className="surface-card p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-[#E1E6E2] pb-4">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-[#74817C]">
                    {isHi ? "परिवार सारांश" : "Your Family Care Overview"}
                  </div>
                  <div className="text-lg font-bold text-[#202B29] mt-0.5">
                    Mr Rajesh Rao · Nagpur
                  </div>
                </div>
                <span className="rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-3 py-1 text-xs font-semibold text-[#174C43]">
                  Live
                </span>
              </div>

              <div className="space-y-3">
                <div className="flex items-start gap-3 rounded-xl bg-[#E6F4EA] border border-[#B7DFC2] p-3.5">
                  <CheckCircle2 className="w-5 h-5 text-[#135A35] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-sm font-semibold text-[#135A35]">
                      {isHi ? "किराना और दूध डिलीवरी — सत्यापित" : "Fresh Grocery & Milk — Verified Completed"}
                    </div>
                    <div className="text-xs text-[#2B6E4B] mt-0.5">
                      {isHi ? "राजेश जी द्वारा ओटीपी से पुष्टि" : "Confirmed via 6-digit OTP by Mr Rajesh Rao"}
                    </div>
                  </div>
                </div>

                <div className="flex items-start gap-3 rounded-xl bg-[#FFFAEB] border border-[#FEDF89] p-3.5">
                  <KeyRound className="w-5 h-5 text-[#B54708] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-sm font-semibold text-[#B54708]">
                      {isHi ? "पड़ोसी मुलाकात — ओटीपी का इंतज़ार" : "Neighbour Visit — Awaiting OTP"}
                    </div>
                    <div className="text-xs text-[#8C3A08] mt-0.5">
                      {isHi ? "अमित शर्मा ने पुष्टि का अनुरोध किया है" : "Mr Amit Sharma requested completion verification"}
                    </div>
                  </div>
                </div>

                <div className="flex items-start gap-3 rounded-xl bg-[#F7F8F6] border border-[#E1E6E2] p-3.5">
                  <Sparkles className="w-5 h-5 text-[#397C70] shrink-0 mt-0.5" />
                  <div>
                    <div className="text-sm font-semibold text-[#202B29]">
                      {isHi ? "चेक-इन मॉनिटर एजेंट" : "Check-in Monitor Agent"}
                    </div>
                    <div className="text-xs text-[#52605B] mt-0.5">
                      {isHi
                        ? "सुबह का चेक-इन बाकी — इसे इमरजेंसी नहीं माना गया है।"
                        : "Morning check-in pending — gentle family call suggested (not auto-emergency)."}
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2 text-xs text-[#74817C]">
                <span>EN / हिंदी · Voice Ready</span>
                <span>Ambulance 108 Integrated</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="bg-white border-y border-[#E1E6E2] py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-8">
          <div className="max-w-2xl mb-10">
            <h2 className="text-3xl font-bold tracking-tight text-[#202B29]">
              {isHi
                ? "देखभाल, सुरक्षा और भरोसे के लिए एक सरल मंच"
                : "Thoughtful technology designed around human trust"}
            </h2>
            <p className="text-[#52605B] mt-2">
              {isHi
                ? "परिवार के लिए पूरी जानकारी और बुजुर्गों के लिए बेहद आसान स्क्रीन।"
                : "Deep coordination tools for families, paired with a calm, high-contrast experience for independent seniors."}
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {features.map((f) => {
              const Icon = f.icon;
              return (
                <div key={f.title} className="rounded-2xl border border-[#E1E6E2] bg-[#F7F8F6]/60 p-6 space-y-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#E8F0EB] text-[#174C43]">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="font-bold text-base text-[#202B29]">{f.title}</h3>
                  <p className="text-sm text-[#52605B] leading-relaxed">{f.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How OTP Verification Works */}
      <section id="how-it-works" className="max-w-7xl mx-auto px-4 sm:px-8 py-16">
        <div className="max-w-2xl mb-10">
          <h2 className="text-3xl font-bold tracking-tight text-[#202B29]">
            {isHi ? "ओटीपी आधारित काम की पुष्टि" : "How task verification stops false completions"}
          </h2>
          <p className="text-[#52605B] mt-2">
            {isHi
              ? "हर मुलाकात तभी पूरी मानी जाती है जब वरिष्ठ सदस्य खुद उसकी पुष्टि करें।"
              : "Every Neighbour visit is cryptographically gated behind a hashed, time-limited OTP sent exclusively to the elderly resident."}
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
          {steps.map((s) => (
            <div key={s.n} className="surface-card p-5 space-y-2.5">
              <div className="text-xs font-bold tracking-widest text-[#397C70]">{s.n}</div>
              <h3 className="font-bold text-base text-[#202B29]">{s.title}</h3>
              <p className="text-sm text-[#52605B] leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-[#E1E6E2] bg-white py-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-8 flex flex-wrap items-center justify-between gap-4 text-sm text-[#74817C]">
          <div className="flex items-center gap-2.5">
            <BrandLogo size={24} />
            <span className="font-semibold text-[#174C43]">{t("brand")}</span>
            <span>· Demo Edition (Fictional Nagpur Data)</span>
          </div>
          <div>Emergency Ambulance (India): <strong className="text-[#B42318]">108</strong></div>
        </div>
      </footer>
    </div>
  );
}
