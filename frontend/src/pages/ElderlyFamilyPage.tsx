import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Mic, Phone, PhoneCall, Users } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { formatTelHref, pickText } from "@/lib/utils";
import { useToast } from "@/context/ToastContext";
import { useElderlyUI } from "@/components/layout/ElderlyShell";
import type { CareMember, ElderlyProfile } from "@/types";

export function ElderlyFamilyPage() {
  const { i18n } = useTranslation();
  const { showToast } = useToast();
  const { openAssistant } = useElderlyUI();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [profile, setProfile] = useState<ElderlyProfile | null>(null);
  const [members, setMembers] = useState<CareMember[]>([]);
  const [confirmCall, setConfirmCall] = useState<{ name: string; phone: string } | null>(null);
  const [dialed, setDialed] = useState<{ name: string; phone: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [p, m] = await Promise.all([
        apiRequest<ElderlyProfile>("/api/care-circle/profile"),
        apiRequest<CareMember[]>("/api/care-circle/members"),
      ]);
      setProfile(p);
      setMembers(m.filter((x) => x.role !== "elderly" && x.role !== "admin"));
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleConfirmCall = async () => {
    if (!confirmCall) return;
    try {
      await apiRequest("/api/emergency/trigger", {
        method: "POST",
        body: JSON.stringify({
          action_type: "call_family",
          target_name: confirmCall.name,
          target_phone: confirmCall.phone,
          confirmed: true,
        }),
      });
    } catch {
      // still let user dial even if logging hits a transient error
    }
    setDialed(confirmCall);
    window.location.href = formatTelHref(confirmCall.phone);
    setConfirmCall(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-[#174C43] flex items-center gap-3">
            <Users className="w-8 h-8" />
            {lang === "hi" ? "मेरा परिवार और पड़ोसी" : "My Family & Neighbours"}
          </h1>
          <p className="text-lg text-[#52605B] mt-1">
            {lang === "hi"
              ? "फोन लगाने से पहले हम आपसे एक बार पुष्टि करेंगे।"
              : "Tap any person to call them. We always ask once to confirm before dialing."}
          </p>
        </div>
        <button
          type="button"
          onClick={() => openAssistant(lang === "hi" ? "मेरी बेटी को फोन लगाओ" : "Call my daughter")}
          className="inline-flex items-center gap-2 rounded-2xl bg-[#174C43] px-5 py-3.5 text-base font-bold text-white hover:bg-[#103730]"
        >
          <Mic className="w-5 h-5" />
          {lang === "hi" ? "बोलकर कॉल करें" : "Call by Voice"}
        </button>
      </div>

      {dialed && (
        <div className="rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] p-5 text-base text-[#202B29]">
          <div className="font-extrabold text-[#174C43]">
            {lang === "hi"
              ? `${dialed.name} (${dialed.phone}) के लिए फोन स्क्रीन खोली गई।`
              : `Calling screen requested for ${dialed.name} (${dialed.phone}).`}
          </div>
          <p className="text-sm text-[#52605B] mt-1">
            {lang === "hi"
              ? "कृपया अपने फोन पर कॉल पूरा करें। ऐप यह पुष्टि नहीं कर सकता कि कॉल लग गई है या नहीं।"
              : "Please finish the call on your phone. This app cannot confirm whether the call was answered."}
          </p>
        </div>
      )}

      {confirmCall && (
        <div className="rounded-3xl border-2 border-[#174C43] bg-[#E8F0EB] p-6 sm:p-8 text-center space-y-4">
          <PhoneCall className="w-12 h-12 text-[#174C43] mx-auto" />
          <h2 className="text-2xl sm:text-3xl font-extrabold text-[#174C43]">
            {lang === "hi"
              ? `क्या आप ${confirmCall.name} को फोन करना चाहते हैं?`
              : `Would you like to call ${confirmCall.name}?`}
          </h2>
          <div className="text-2xl font-bold text-[#202B29]">{confirmCall.phone}</div>
          <div className="flex flex-col sm:flex-row justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={handleConfirmCall}
              className="rounded-2xl bg-[#174C43] px-8 py-4 text-xl font-extrabold text-white hover:bg-[#103730]"
            >
              {lang === "hi" ? "हाँ, फोन लगाएँ" : "YES, CALL NOW"}
            </button>
            <button
              type="button"
              onClick={() => setConfirmCall(null)}
              className="rounded-2xl border-2 border-[#202B29]/25 bg-white px-8 py-4 text-xl font-bold text-[#202B29]"
            >
              {lang === "hi" ? "रद्द करें" : "CANCEL"}
            </button>
          </div>
        </div>
      )}

      {/* Primary Contact Highlight */}
      {profile?.primary_contact_phone && (
        <section className="elderly-card p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-[#174C43]">
          <div>
            <div className="text-sm font-bold text-[#397C70]">
              {lang === "hi" ? "मुख्य परिवार संपर्क" : "Primary Family Contact"}
            </div>
            <div className="text-2xl font-extrabold text-[#202B29] mt-0.5">
              {profile.primary_contact_name}
            </div>
            <div className="text-lg font-semibold text-[#174C43] mt-1">
              {profile.primary_contact_phone}
            </div>
          </div>
          <button
            type="button"
            onClick={() =>
              setConfirmCall({
                name: profile.primary_contact_name,
                phone: profile.primary_contact_phone,
              })
            }
            className="inline-flex items-center justify-center gap-2.5 rounded-2xl bg-[#174C43] px-7 py-4 text-xl font-extrabold text-white hover:bg-[#103730]"
          >
            <Phone className="w-6 h-6" />
            {lang === "hi" ? "फोन लगाएँ" : "Call Now"}
          </button>
        </section>
      )}

      {/* Other Family / Helper Members */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {members.map((m) => (
          <div key={m.id} className="elderly-card p-5 space-y-3">
            <div>
              <div className="text-xl font-extrabold text-[#202B29]">{m.full_name}</div>
              <div className="text-base text-[#52605B]">
                {pickText(m.relationship_label, m.relationship_label_hi, lang)}
              </div>
              <div className="text-sm text-[#52605B] mt-1">{m.availability}</div>
            </div>
            {m.phone ? (
              <button
                type="button"
                onClick={() => setConfirmCall({ name: m.full_name, phone: m.phone })}
                className="w-full inline-flex items-center justify-center gap-2 rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] px-5 py-3.5 text-lg font-bold text-[#174C43] hover:bg-[#DCE7E0]"
              >
                <Phone className="w-5 h-5" />
                {m.phone}
              </button>
            ) : (
              <div className="text-sm text-[#74817C]">
                {lang === "hi" ? "फोन नंबर उपलब्ध नहीं है" : "No phone number saved"}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
