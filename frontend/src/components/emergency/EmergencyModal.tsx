import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertOctagon,
  Hospital as HospitalIcon,
  Info,
  Phone,
  PhoneCall,
  Stethoscope,
  Users,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { formatTelHref } from "@/lib/utils";
import { useToast } from "@/context/ToastContext";
import type { Hospital } from "@/types";
import { HospitalMap } from "../shared/HospitalMap";

interface EmergencyModalProps {
  open: boolean;
  onClose: () => void;
}

interface PendingConfirm {
  action_type: string;
  label: string;
  phone: string;
}

export function EmergencyModal({ open, onClose }: EmergencyModalProps) {
  const { t, i18n } = useTranslation();
  const { showToast } = useToast();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [contacts, setContacts] = useState<any>(null);
  const [hospitalsData, setHospitalsData] = useState<{
    hospitals: Hospital[];
    center?: { lat: number; lng: number };
    using_user_location?: boolean;
    note?: string;
    disclaimer?: string;
    retrieved_at?: string;
    city?: string;
  } | null>(null);
  const [showHospitals, setShowHospitals] = useState(false);
  const [loadingHospitals, setLoadingHospitals] = useState(false);
  const [confirming, setConfirming] = useState<PendingConfirm | null>(null);
  const [lastCallState, setLastCallState] = useState<{
    label: string;
    phone: string;
    action_type: string;
  } | null>(null);

  useEffect(() => {
    if (!open) return;
    setConfirming(null);
    setShowHospitals(false);
    setLastCallState(null);
    apiRequest("/api/emergency/contacts")
      .then(setContacts)
      .catch(() => {});
  }, [open]);

  if (!open) return null;

  const loadHospitals = async (lat?: number, lng?: number) => {
    setLoadingHospitals(true);
    try {
      const city = contacts?.city || "Nagpur";
      if (lat !== undefined && lng !== undefined) {
        const geo = await apiRequest<any>(
          `/api/emergency/hospitals?city=${encodeURIComponent(city)}&lat=${lat}&lng=${lng}`
        );
        setHospitalsData(geo);
      } else {
        const res = await apiRequest<any>("/api/research/hospitals", {
          method: "POST",
          body: JSON.stringify({ city }),
        });
        setHospitalsData(res);
      }
    } catch {
      const fallback = await apiRequest<any>("/api/emergency/hospitals?city=Nagpur").catch(() => null);
      if (fallback) setHospitalsData(fallback);
    } finally {
      setLoadingHospitals(false);
    }
  };

  const toggleHospitals = () => {
    const next = !showHospitals;
    setShowHospitals(next);
    if (next && !hospitalsData) {
      loadHospitals();
    }
  };

  const requestLocation = () => {
    if (!navigator.geolocation) {
      showToast(
        lang === "hi"
          ? "इस ब्राउज़र में लोकेशन सुविधा उपलब्ध नहीं है।"
          : "Location is not supported in this browser.",
        "error"
      );
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => loadHospitals(pos.coords.latitude, pos.coords.longitude),
      () =>
        showToast(
          lang === "hi"
            ? "लोकेशन की अनुमति नहीं मिली — शहर के अस्पताल दिखा रहे हैं।"
            : "Location permission denied — showing city hospitals.",
          "info"
        )
    );
  };

  const executeConfirmedAction = async () => {
    if (!confirming) return;
    try {
      await apiRequest("/api/emergency/trigger", {
        method: "POST",
        body: JSON.stringify({
          action_type: confirming.action_type,
          target_name: confirming.label,
          target_phone: confirming.phone,
          confirmed: true,
        }),
      });
      setLastCallState({
        label: confirming.label,
        phone: confirming.phone,
        action_type: confirming.action_type,
      });
      showToast(
        lang === "hi"
          ? "आपातकालीन अनुरोध दर्ज हो गया और परिवार को सूचना भेजी गई।"
          : "Emergency request recorded and family notified where connected.",
        "success"
      );
      // Opens device dialer — never claims call connected/completed!
      window.location.href = formatTelHref(confirming.phone);
      setConfirming(null);
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  const doc = contacts?.family_doctor;
  const familyName = contacts?.primary_contact_name || "";
  const familyPhone = contacts?.primary_contact_phone || "";
  const doctorName = doc?.full_name || "";
  const doctorPhone = doc?.phone || "";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 overflow-y-auto">
      <div className="relative w-full max-w-3xl rounded-3xl bg-white shadow-2xl border-2 border-[#B42318]/40 max-h-[92vh] overflow-y-auto">
        <div className="sticky top-0 z-10 flex items-center justify-between bg-[#B42318] px-6 py-4 text-white rounded-t-[22px]">
          <div className="flex items-center gap-3">
            <AlertOctagon className="w-8 h-8 shrink-0" />
            <div>
              <h2 className="text-2xl font-extrabold">{t("emergency.title")}</h2>
              <p className="text-xs text-red-100">{t("emergency.demoBadge")}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl p-2 hover:bg-white/15"
            aria-label={t("common.close")}
          >
            <X className="w-7 h-7" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          {lastCallState && (
            <div className="rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] p-5 space-y-3">
              <div className="flex items-start gap-3">
                <Info className="w-6 h-6 text-[#174C43] shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <div className="text-xl font-extrabold text-[#174C43]">
                    {lang === "hi"
                      ? `कॉल स्क्रीन खोली गई: ${lastCallState.phone}`
                      : `Calling screen requested for ${lastCallState.phone}`}
                  </div>
                  <p className="text-base text-[#202B29]">
                    {lang === "hi"
                      ? "महत्वपूर्ण: कॉल स्क्रीन खुलने का मतलब यह नहीं है कि कॉल लग गई है या पूरी हुई है। कृपया अपने फोन पर कॉल पूरा करें। आपका अनुरोध दर्ज कर लिया गया है और इंटरनेट उपलब्ध होने पर परिवार को सूचना भेजी गई है।"
                      : "Important: Opening your phone's calling screen does NOT confirm that the ambulance or contact has been reached. Please complete the call on your phone. Your emergency request has been recorded and authorised family notified where connectivity is available."}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-3">
                <a
                  href={formatTelHref(lastCallState.phone)}
                  className="inline-flex items-center gap-2 rounded-2xl bg-[#B42318] px-6 py-3 text-lg font-extrabold text-white"
                >
                  <Phone className="w-5 h-5" />
                  {lang === "hi" ? `दोबारा डायल करें: ${lastCallState.phone}` : `Dial ${lastCallState.phone} Again`}
                </a>
                {lastCallState.action_type === "ambulance_108" && familyPhone && (
                  <button
                    type="button"
                    onClick={() =>
                      setConfirming({
                        action_type: "call_family",
                        label: familyName || (lang === "hi" ? "परिवार सदस्य" : "Family Member"),
                        phone: familyPhone,
                      })
                    }
                    className="inline-flex items-center gap-2 rounded-2xl border-2 border-[#174C43] bg-white px-6 py-3 text-lg font-bold text-[#174C43]"
                  >
                    <Users className="w-5 h-5" />
                    {lang === "hi" ? "परिवार को भी कॉल करें" : "Also Contact Family"}
                  </button>
                )}
              </div>
            </div>
          )}

          {confirming ? (
            <div className="rounded-3xl border-2 border-[#B42318] bg-[#FEF3F2] p-6 sm:p-8 text-center space-y-5">
              <PhoneCall className="w-14 h-14 text-[#B42318] mx-auto" />
              <h3 className="text-2xl sm:text-3xl font-extrabold text-[#7A1B13]">
                {confirming.action_type === "ambulance_108"
                  ? lang === "hi"
                    ? "क्या आप 108 पर कॉल करना चाहते हैं?"
                    : "Do you want to call Ambulance 108?"
                  : lang === "hi"
                  ? `क्या आप ${confirming.label} को फोन करना चाहते हैं?`
                  : `Do you want to call ${confirming.label}?`}
              </h3>
              <div className="text-3xl sm:text-4xl font-black text-[#202B29] tracking-wide">
                {confirming.phone}
              </div>
              <p className="text-base text-[#52605B]">
                {lang === "hi"
                  ? "पुष्टि करने पर आपके फोन की कॉल स्क्रीन खुलेगी और परिवार को सूचना भेजी जाएगी।"
                  : "After you confirm, your device calling screen will open and your family will be notified where connected."}
              </p>
              <div className="flex flex-col sm:flex-row justify-center gap-4 pt-2">
                <button
                  type="button"
                  onClick={executeConfirmedAction}
                  className="inline-flex items-center justify-center gap-2.5 rounded-2xl bg-[#B42318] px-8 py-5 text-xl font-extrabold text-white hover:bg-[#912018]"
                >
                  <Phone className="w-6 h-6" />
                  {confirming.action_type === "ambulance_108"
                    ? lang === "hi"
                      ? "हाँ, 108 पर कॉल करें"
                      : "YES, CALL 108"
                    : lang === "hi"
                    ? "हाँ, अभी कॉल करें"
                    : `YES, CALL ${confirming.phone}`}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirming(null)}
                  className="rounded-2xl border-2 border-[#202B29]/25 bg-white px-8 py-5 text-xl font-bold text-[#202B29] hover:bg-[#F7F8F6]"
                >
                  {lang === "hi" ? "रद्द करें" : "CANCEL"}
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <button
                  type="button"
                  onClick={() =>
                    setConfirming({
                      action_type: "ambulance_108",
                      label: lang === "hi" ? "एम्बुलेंस 108" : "Ambulance 108",
                      phone: "108",
                    })
                  }
                  className="sm:col-span-2 flex items-center justify-between rounded-2xl bg-[#B42318] p-6 text-left text-white hover:bg-[#912018] transition-colors"
                >
                  <div className="flex items-center gap-4">
                    <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/15">
                      <Phone className="w-8 h-8" />
                    </div>
                    <div>
                      <div className="text-2xl sm:text-3xl font-extrabold">
                        {t("emergency.callAmbulance")}
                      </div>
                      <div className="text-base text-red-100 mt-0.5">
                        {t("emergency.ambulanceSub")}
                      </div>
                    </div>
                  </div>
                  <span className="text-4xl font-black tracking-wide pl-3">108</span>
                </button>

                <button
                  type="button"
                  disabled={!familyPhone}
                  onClick={() =>
                    setConfirming({
                      action_type: "call_family",
                      label: familyName || (lang === "hi" ? "परिवार सदस्य" : "Family Member"),
                      phone: familyPhone,
                    })
                  }
                  className="flex items-center gap-3.5 rounded-2xl border-2 border-[#D4DCD7] bg-white p-5 text-left hover:border-[#174C43] hover:bg-[#E8F0EB] disabled:opacity-60 transition-colors"
                >
                  <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-[#E8F0EB] text-[#174C43]">
                    <Users className="w-7 h-7" />
                  </div>
                  <div>
                    <div className="font-bold text-lg text-[#202B29]">
                      {t("emergency.contactFamily")}
                    </div>
                    <div className="text-sm text-[#52605B]">
                      {familyName || (lang === "hi" ? "संपर्क दर्ज नहीं" : "Not configured")}
                    </div>
                    <div className="text-sm font-bold text-[#174C43]">
                      {familyPhone || (lang === "hi" ? "नंबर जोड़ना बाकी है" : "No number saved")}
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  disabled={!doctorPhone}
                  onClick={() =>
                    setConfirming({
                      action_type: "call_doctor",
                      label: doctorName || (lang === "hi" ? "पारिवारिक डॉक्टर" : "Family Doctor"),
                      phone: doctorPhone,
                    })
                  }
                  className="flex items-center gap-3.5 rounded-2xl border-2 border-[#D4DCD7] bg-white p-5 text-left hover:border-[#174C43] hover:bg-[#E8F0EB] disabled:opacity-60 transition-colors"
                >
                  <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-[#E8F0EB] text-[#174C43]">
                    <Stethoscope className="w-7 h-7" />
                  </div>
                  <div>
                    <div className="font-bold text-lg text-[#202B29]">
                      {t("emergency.contactDoctor")}
                    </div>
                    <div className="text-sm text-[#52605B]">
                      {doctorName || (lang === "hi" ? "डॉक्टर दर्ज नहीं" : "Not configured")}
                    </div>
                    <div className="text-sm font-bold text-[#174C43]">
                      {doctorPhone || (lang === "hi" ? "नंबर जोड़ना बाकी है" : "No number saved")}
                    </div>
                  </div>
                </button>
              </div>

              <button
                type="button"
                onClick={toggleHospitals}
                className="w-full flex items-center justify-between rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] px-5 py-4 text-lg font-bold text-[#174C43] hover:bg-[#DCE7E0]"
              >
                <span className="flex items-center gap-2.5">
                  <HospitalIcon className="w-6 h-6" />
                  {t("emergency.findHospitals")}
                </span>
                <span className="text-base">{showHospitals ? "▲" : "▼"}</span>
              </button>

              {showHospitals && loadingHospitals && (
                <div className="rounded-2xl border border-[#D4DCD7] bg-[#F7F8F6] p-6 text-center text-base font-medium text-[#174C43]">
                  {lang === "hi"
                    ? "अस्पतालों की जानकारी खोजी जा रही है..."
                    : "Searching published hospital information..."}
                </div>
              )}

              {showHospitals && !loadingHospitals && hospitalsData && (
                <HospitalMap
                  hospitals={hospitalsData.hospitals}
                  center={hospitalsData.center}
                  usingUserLocation={hospitalsData.using_user_location}
                  onRequestLocation={requestLocation}
                  note={hospitalsData.note}
                  disclaimer={hospitalsData.disclaimer}
                  retrievedAt={hospitalsData.retrieved_at}
                  city={hospitalsData.city || contacts?.city || "Nagpur"}
                />
              )}

              {contacts && (
                <div className="rounded-2xl bg-[#F7F8F6] border border-[#E1E6E2] p-4 space-y-1.5 text-sm">
                  <div className="font-bold text-[#202B29]">{t("emergency.viewContacts")}</div>
                  <div className="text-[#52605B]">
                    <strong>{lang === "hi" ? "प्राथमिकता:" : "Priority:"}</strong>{" "}
                    {contacts.emergency_priority}
                  </div>
                  <div className="text-[#52605B]">
                    <strong>{lang === "hi" ? "पसंदीदा अस्पताल:" : "Preferred Hospital:"}</strong>{" "}
                    {contacts.preferred_hospital || "—"}
                  </div>
                  {contacts.secondary_contact_name && (
                    <div className="text-[#52605B]">
                      <strong>{lang === "hi" ? "दूसरा संपर्क:" : "Secondary Contact:"}</strong>{" "}
                      {contacts.secondary_contact_name}{" "}
                      {contacts.secondary_contact_phone && `(${contacts.secondary_contact_phone})`}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
