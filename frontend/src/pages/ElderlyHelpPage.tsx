import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertOctagon,
  ExternalLink,
  Hospital as HospitalIcon,
  Mic,
  Phone,
  ShieldCheck,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useElderlyUI } from "@/components/layout/ElderlyShell";
import { HospitalMap } from "@/components/shared/HospitalMap";
import type { AssistantSource, Hospital } from "@/types";

export function ElderlyHelpPage() {
  const { i18n } = useTranslation();
  const { openAssistant, openEmergency } = useElderlyUI();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [city, setCity] = useState("Nagpur");
  const [hospitalsData, setHospitalsData] = useState<{
    hospitals: Hospital[];
    center?: { lat: number; lng: number };
    note?: string;
    disclaimer?: string;
    retrieved_at?: string;
    city?: string;
  } | null>(null);
  const [helplineData, setHelplineData] = useState<{
    answer: string;
    sources: AssistantSource[];
    disclaimer: string;
    retrieved_at: string;
  } | null>(null);
  const [loadingHosp, setLoadingHosp] = useState(false);
  const [loadingHelp, setLoadingHelp] = useState(false);

  const findHospitals = async () => {
    setLoadingHosp(true);
    try {
      const res = await apiRequest<any>("/api/research/hospitals", {
        method: "POST",
        body: JSON.stringify({ city }),
      });
      setHospitalsData(res);
    } finally {
      setLoadingHosp(false);
    }
  };

  const findSeniorHelpline = async () => {
    setLoadingHelp(true);
    try {
      const res = await apiRequest<any>("/api/research/guidelines", {
        method: "POST",
        body: JSON.stringify({
          topic: "India government senior citizen helpline Elderline 14567 welfare schemes",
        }),
      });
      setHelplineData(res);
    } finally {
      setLoadingHelp(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold text-[#174C43]">
          {lang === "hi" ? "मदद और सहायता" : "Help & Support"}
        </h1>
        <p className="text-lg text-[#52605B] mt-1">
          {lang === "hi"
            ? "किसी भी समय मदद मांगें या नजदीकी अस्पताल की जानकारी देखें।"
            : "Get immediate emergency help, talk to Care Assistant, or view hospital information."}
        </p>
      </div>

      {/* Big Emergency & Assistant Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <button
          type="button"
          onClick={() => openAssistant()}
          className="flex items-center gap-4 rounded-3xl bg-[#174C43] p-6 text-left text-white hover:bg-[#103730]"
        >
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/15">
            <Mic className="w-9 h-9" />
          </div>
          <div>
            <div className="text-2xl font-extrabold">
              {lang === "hi" ? "केयर असिस्टेंट से बात करें" : "Talk to Care Assistant"}
            </div>
            <div className="text-sm text-emerald-100 mt-1">
              {lang === "hi" ? "हिंदी या अंग्रेज़ी में बोलें" : "Speak in English or Hindi"}
            </div>
          </div>
        </button>

        <button
          type="button"
          onClick={openEmergency}
          className="flex items-center gap-4 rounded-3xl bg-[#B42318] p-6 text-left text-white hover:bg-[#912018]"
        >
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/15">
            <AlertOctagon className="w-9 h-9" />
          </div>
          <div>
            <div className="text-2xl font-extrabold">
              {lang === "hi" ? "आपातकालीन मदद (108)" : "Emergency Help (108)"}
            </div>
            <div className="text-sm text-red-100 mt-1">
              {lang === "hi" ? "एम्बुलेंस और परिवार को कॉल करें" : "Call Ambulance 108 or Family"}
            </div>
          </div>
        </button>
      </div>

      {/* Find Nearby Hospitals */}
      <section className="elderly-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2.5">
            <HospitalIcon className="w-7 h-7 text-[#174C43]" />
            {lang === "hi" ? "नजदीकी अस्पताल खोजें" : "Find Nearby Hospitals"}
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={lang === "hi" ? "शहर चुनें" : "Select city"}
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="rounded-xl border-2 border-[#D7E0DA] bg-white px-3.5 py-2 text-base font-bold text-[#202B29]"
            >
              <option value="Nagpur">Nagpur</option>
              <option value="Mumbai">Mumbai</option>
              <option value="Pune">Pune</option>
              <option value="Delhi">Delhi</option>
              <option value="Wardha">Wardha</option>
            </select>
            <button
              type="button"
              onClick={findHospitals}
              disabled={loadingHosp}
              className="rounded-2xl bg-[#174C43] px-5 py-2.5 text-base font-bold text-white hover:bg-[#103730] disabled:opacity-60"
            >
              {loadingHosp
                ? lang === "hi"
                  ? "खोज रहे हैं..."
                  : "Searching..."
                : lang === "hi"
                ? "अस्पताल दिखाएँ"
                : "Show Hospitals"}
            </button>
          </div>
        </div>

        {hospitalsData && (
          <HospitalMap
            hospitals={hospitalsData.hospitals}
            center={hospitalsData.center}
            note={hospitalsData.note}
            disclaimer={hospitalsData.disclaimer}
            retrievedAt={hospitalsData.retrieved_at}
            city={hospitalsData.city || city}
          />
        )}
      </section>

      {/* National Senior Citizen Helpline */}
      <section className="elderly-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2">
              <ShieldCheck className="w-7 h-7 text-[#174C43]" />
              {lang === "hi" ? "वरिष्ठ नागरिक हेल्पलाइन (14567)" : "Senior Citizen Helpline (14567)"}
            </h2>
            <p className="text-base text-[#52605B] mt-1">
              {lang === "hi"
                ? "भारत सरकार की निःशुल्क वरिष्ठ नागरिक सहायता सेवा (Elderline)।"
                : "Official Government of India support information for senior citizens."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href="tel:14567"
              className="inline-flex items-center gap-2 rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] px-5 py-3 text-base font-extrabold text-[#174C43]"
            >
              <Phone className="w-5 h-5" />
              14567
            </a>
            <button
              type="button"
              onClick={findSeniorHelpline}
              disabled={loadingHelp}
              className="rounded-2xl bg-[#174C43] px-5 py-3 text-base font-bold text-white disabled:opacity-60"
            >
              {loadingHelp
                ? lang === "hi"
                  ? "जानकारी ला रहे हैं..."
                  : "Loading..."
                : lang === "hi"
                ? "आधिकारिक जानकारी देखें"
                : "View Official Info"}
            </button>
          </div>
        </div>

        {helplineData && (
          <div className="rounded-2xl bg-[#F7F8F6] border border-[#D7E0DA] p-4 space-y-3">
            <p className="text-base text-[#202B29]">{helplineData.answer}</p>
            <div className="space-y-1.5">
              {helplineData.sources.map((s, idx) => (
                <a
                  key={`${s.url}-${idx}`}
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1.5 text-sm font-semibold text-[#397C70] hover:underline"
                >
                  <ExternalLink className="w-4 h-4 shrink-0" />
                  <span>{s.title || s.url}</span>
                </a>
              ))}
            </div>
            <p className="text-xs text-[#7A3205] bg-[#FFFAEB] border border-[#FEDF89] rounded-xl px-3 py-2">
              {helplineData.disclaimer}
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
