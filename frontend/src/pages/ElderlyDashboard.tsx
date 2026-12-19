import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertOctagon,
  CalendarDays,
  CheckCircle2,
  KeyRound,
  MessageSquare,
  Mic,
  Phone,
  Stethoscope,
  Users,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { extractOtpFromSms, formatDateTime, pickText } from "@/lib/utils";
import type { Appointment, CareTask, CheckIn, ElderlyProfile, SimulatedSMS } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { useElderlyUI } from "@/components/layout/ElderlyShell";

export function ElderlyDashboard() {
  const { t, i18n } = useTranslation();
  const { user, lastEventTick } = useAuth();
  const { showToast } = useToast();
  const { openAssistant, openEmergency } = useElderlyUI();
  const navigate = useNavigate();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [now, setNow] = useState(new Date());
  const [profile, setProfile] = useState<ElderlyProfile | null>(null);
  const [checkins, setCheckins] = useState<CheckIn[]>([]);
  const [tasks, setTasks] = useState<CareTask[]>([]);
  const [smsInbox, setSmsInbox] = useState<SimulatedSMS[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [otpInputs, setOtpInputs] = useState<Record<number, string>>({});
  const [verifyingId, setVerifyingId] = useState<number | null>(null);

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(id);
  }, []);

  const loadData = useCallback(async () => {
    try {
      const [prof, cis, ts, sms, appts] = await Promise.all([
        apiRequest<ElderlyProfile>("/api/care-circle/profile"),
        apiRequest<CheckIn[]>("/api/checkins"),
        apiRequest<CareTask[]>("/api/tasks"),
        apiRequest<SimulatedSMS[]>("/api/notifications/sms-inbox"),
        apiRequest<Appointment[]>("/api/appointments"),
      ]);
      setProfile(prof);
      setCheckins(cis);
      setTasks(ts);
      setSmsInbox(sms);
      setAppointments(appts);
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    loadData();
  }, [loadData, lastEventTick]);

  const hour = now.getHours();
  const greeting =
    hour < 12
      ? t("elderly.goodMorning")
      : hour < 17
      ? t("elderly.goodAfternoon")
      : t("elderly.goodEvening");

  const shortName = (user?.full_name || "Mr Rajesh").replace(/\s+Rao$/i, "");
  const missedCheckin = checkins.find((c) => c.status === "missed");
  const pendingCheckin = checkins.find((c) => c.status === "pending");
  const awaitingTasks = tasks.filter(
    (tk) => tk.status === "Awaiting Verification" || tk.status === "Verification Failed"
  );
  const activeTasks = tasks.filter((tk) => tk.status !== "Cancelled");
  const nextAppointment = appointments.find((a) =>
    ["Confirmed", "Requested", "Rescheduled"].includes(a.status)
  );

  const handleQuickCheckIn = async (mood: string) => {
    try {
      await apiRequest("/api/checkins/quick-checkin", {
        method: "POST",
        body: JSON.stringify({
          mood,
          response_note:
            mood === "good" ? "I am feeling well today." : "Please call me when free.",
        }),
      });
      showToast(
        mood === "good"
          ? t("elderly.checkInDone")
          : lang === "hi"
          ? "परिवार को आपका संदेश भेज दिया गया है।"
          : "Your family has been asked to call you.",
        "success"
      );
      loadData();
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  const handleVerifyOtp = async (taskId: number) => {
    const code = (otpInputs[taskId] || "").trim();
    if (!/^\d{6}$/.test(code)) {
      showToast(
        lang === "hi"
          ? "कृपया 6 अंकों का सही कोड डालें।"
          : "Please enter a valid 6-digit code.",
        "error"
      );
      return;
    }
    setVerifyingId(taskId);
    try {
      await apiRequest(`/api/tasks/${taskId}/verify-otp`, {
        method: "POST",
        body: JSON.stringify({ otp_code: code }),
      });
      showToast(
        lang === "hi"
          ? "काम की पुष्टि हो गई! आपके परिवार को बता दिया गया है।"
          : "Visit confirmed and completed! Your family has been notified.",
        "success"
      );
      setOtpInputs((prev) => ({ ...prev, [taskId]: "" }));
      loadData();
    } catch (e: any) {
      showToast(e.message, "error");
      loadData();
    } finally {
      setVerifyingId(null);
    }
  };

  const dateText = now.toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
  const timeText = now.toLocaleTimeString(lang === "hi" ? "hi-IN" : "en-IN", {
    hour: "2-digit",
    minute: "2-digit",
  });

  const statusMessage = missedCheckin
    ? lang === "hi"
      ? "आपका सुबह का चेक-इन अभी बाकी है।"
      : "Your morning check-in is still pending."
    : awaitingTasks.length > 0
    ? lang === "hi"
      ? "आपके पड़ोसी की मुलाकात आपकी पुष्टि का इंतज़ार कर रही है।"
      : "Your neighbour's visit is waiting for your confirmation."
    : lang === "hi"
    ? "आज सब कुछ ठीक चल रहा है।"
    : "Everything is going well today.";

  return (
    <div className="space-y-6">
      {/* Top Greeting, Status & Date/Time */}
      <section className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-[#174C43] tracking-tight">
            {greeting}, {shortName}
          </h1>
          <p className="text-xl text-[#202B29] mt-2 font-medium">{statusMessage}</p>
        </div>
        <div className="text-left sm:text-right shrink-0">
          <div className="text-3xl font-extrabold text-[#202B29]">{timeText}</div>
          <div className="text-base font-medium text-[#52605B]">{dateText}</div>
        </div>
      </section>

      {/* 1. VERY LARGE: TALK TO CARE ASSISTANT */}
      <button
        type="button"
        onClick={() => openAssistant()}
        className="w-full flex items-center justify-between gap-4 rounded-3xl bg-[#174C43] border-2 border-[#174C43] p-6 sm:p-7 text-left text-white hover:bg-[#103730] transition-colors"
      >
        <div className="flex items-center gap-5">
          <div className="flex h-20 w-20 shrink-0 items-center justify-center rounded-full bg-white text-[#174C43]">
            <Mic className="w-10 h-10" />
          </div>
          <div>
            <div className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              {lang === "hi" ? "केयर असिस्टेंट से बात करें" : "TALK TO CARE ASSISTANT"}
            </div>
            <div className="text-base sm:text-lg text-emerald-100 mt-1">
              {lang === "hi"
                ? "हिंदी या अंग्रेज़ी में बोलें — मैं मदद करूँगा"
                : "Speak in English or Hindi — tap to ask anything"}
            </div>
          </div>
        </div>
        <span className="hidden sm:inline-flex rounded-2xl bg-white/15 px-4 py-2 text-sm font-bold shrink-0">
          EN / हिंदी
        </span>
      </button>

      {/* 2. VERY LARGE: EMERGENCY HELP */}
      <button
        type="button"
        onClick={openEmergency}
        className="w-full flex items-center justify-between gap-4 rounded-3xl bg-[#B42318] border-2 border-[#B42318] p-6 sm:p-7 text-left text-white hover:bg-[#912018] transition-colors"
      >
        <div className="flex items-center gap-5">
          <div className="flex h-20 w-20 shrink-0 items-center justify-center rounded-2xl bg-white/15">
            <AlertOctagon className="w-10 h-10" />
          </div>
          <div>
            <div className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              {lang === "hi" ? "आपातकालीन सहायता" : "EMERGENCY HELP"}
            </div>
            <div className="text-base sm:text-lg text-red-100 mt-1">
              {lang === "hi"
                ? "एम्बुलेंस 108, परिवार, डॉक्टर और पास के अस्पताल"
                : "Ambulance 108, Family, Doctor & Nearby Hospitals"}
            </div>
          </div>
        </div>
        <span className="text-3xl sm:text-4xl font-black tracking-wide shrink-0">108</span>
      </button>

      {/* Dedicated Verify Completed Task Section (appears prominently when Neighbour marks a task done) */}
      {awaitingTasks.length > 0 && (
        <section
          id="verify-visit"
          className="rounded-3xl border-2 border-[#B54708] bg-[#FFFAEB] p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-2xl font-extrabold text-[#7A3205] flex items-center gap-2.5">
              <KeyRound className="w-7 h-7" />
              {lang === "hi" ? "पूर्ण हुए कार्य की पुष्टि करें (Verify Visit)" : "Verify Completed Task"}
            </h2>
            <span className="rounded-full bg-white border border-[#FEDF89] px-3 py-1 text-xs font-bold text-[#B54708]">
              {lang === "hi" ? "मरीज़ की ओटीपी पुष्टि बाकी" : "Pending Patient Verification"}
            </span>
          </div>
          <p className="text-base text-[#7A3205]">
            {lang === "hi"
              ? "केवल कार्य पूरा होने पर ही नीचे अपने पंजीकृत फोन पर आया 6 अंकों का ओटीपी डालें।"
              : "Only enter the 6-digit OTP received on your phone after your Neighbour has actually finished the visit."}
          </p>
          <div className="space-y-3">
            {awaitingTasks.map((tk) => (
              <div
                key={`verify-${tk.id}`}
                className="rounded-2xl bg-white border-2 border-[#FEDF89] p-5 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-xl font-extrabold text-[#202B29]">
                      {pickText(tk.title, tk.title_hi, lang)}
                    </div>
                    <div className="text-base font-semibold text-[#174C43] mt-0.5">
                      {lang === "hi" ? "आने वाले पड़ोसी:" : "Visiting Neighbour:"}{" "}
                      {tk.assigned_to_name}
                    </div>
                  </div>
                  <StatusBadge status={tk.status} className="text-xs px-3 py-1" />
                </div>
                <div className="flex flex-col sm:flex-row gap-3 pt-1">
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    aria-label={t("elderly.enterOtpLabel")}
                    value={otpInputs[tk.id] || ""}
                    onChange={(e) =>
                      setOtpInputs((prev) => ({
                        ...prev,
                        [tk.id]: e.target.value.replace(/\D/g, ""),
                      }))
                    }
                    placeholder="6-digit OTP"
                    className="sm:w-52 rounded-2xl border-2 border-[#174C43] bg-white px-4 py-3 text-2xl font-bold tracking-[0.2em] text-center"
                  />
                  <button
                    type="button"
                    disabled={verifyingId === tk.id}
                    onClick={() => handleVerifyOtp(tk.id)}
                    className="rounded-2xl bg-[#174C43] px-7 py-3.5 text-lg font-extrabold text-white hover:bg-[#103730] disabled:opacity-60"
                  >
                    {verifyingId === tk.id ? t("common.loading") : t("elderly.confirmVisit")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 3. Today's Tasks */}
      <section id="today-tasks" className="elderly-card p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2.5">
              <KeyRound className="w-7 h-7 text-[#174C43]" />
              {lang === "hi" ? "आज के काम" : "Today's Tasks"}
            </h2>
            {activeTasks.length > 0 && (
              <p className="text-sm font-semibold text-[#52605B] mt-0.5">
                {activeTasks.filter((tk) => tk.status === "Verified Completed").length}/
                {activeTasks.length}{" "}
                {lang === "hi" ? "सत्यापित और पूरे" : "Verified & Completed"}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => navigate("/app/tasks")}
            className="rounded-xl border-2 border-[#D7E0DA] bg-[#F7F8F6] px-4 py-2 text-sm font-bold text-[#174C43] hover:bg-[#E8F0EB]"
          >
            {lang === "hi" ? "सभी काम देखें" : "View All Tasks"}
          </button>
        </div>

        {activeTasks.length === 0 ? (
          <p className="text-lg text-[#52605B]">{t("elderly.noTasks")}</p>
        ) : (
          <div className="space-y-4">
            {activeTasks.slice(0, 4).map((tk) => {
              const needsOtp =
                tk.status === "Awaiting Verification" || tk.status === "Verification Failed";
              return (
                <div
                  key={tk.id}
                  className={`rounded-2xl border-2 p-5 space-y-3 ${
                    needsOtp
                      ? "bg-[#FFFAEB] border-[#FEDF89]"
                      : tk.status === "Verified Completed"
                      ? "bg-[#E8F0EB] border-[#B7DFC2]"
                      : "bg-[#F7F8F6] border-[#E1E6E2]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xl font-bold text-[#202B29]">
                      {pickText(tk.title, tk.title_hi, lang)}
                    </div>
                    <StatusBadge status={tk.status} className="text-sm px-3.5 py-1" />
                  </div>
                  <p className="text-base text-[#52605B]">
                    {pickText(tk.description, tk.description_hi, lang)}
                  </p>
                  <div className="text-sm font-semibold text-[#174C43]">
                    {tk.assigned_to_name} · {formatDateTime(tk.scheduled_at, lang)}
                  </div>

                  {needsOtp && (
                    <div className="pt-3 border-t border-[#FEDF89] space-y-3">
                      <label className="block text-base font-bold text-[#7A3205]">
                        {t("elderly.enterOtpLabel")}
                      </label>
                      <div className="flex flex-col sm:flex-row gap-3">
                        <input
                          type="text"
                          inputMode="numeric"
                          maxLength={6}
                          value={otpInputs[tk.id] || ""}
                          onChange={(e) =>
                            setOtpInputs((prev) => ({
                              ...prev,
                              [tk.id]: e.target.value.replace(/\D/g, ""),
                            }))
                          }
                          placeholder="123456"
                          className="sm:w-48 rounded-2xl border-2 border-[#174C43] bg-white px-4 py-3 text-2xl font-bold tracking-[0.2em] text-center"
                        />
                        <button
                          type="button"
                          disabled={verifyingId === tk.id}
                          onClick={() => handleVerifyOtp(tk.id)}
                          className="rounded-2xl bg-[#174C43] px-6 py-3.5 text-lg font-extrabold text-white hover:bg-[#103730] disabled:opacity-60"
                        >
                          {verifyingId === tk.id ? t("common.loading") : t("elderly.confirmVisit")}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 4. Check In & 5. Contact Family */}
      <section className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="elderly-card p-6 space-y-4">
          <h2 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2.5">
            <CheckCircle2 className="w-7 h-7 text-[#174C43]" />
            {lang === "hi" ? "चेक-इन" : "Check In"}
          </h2>
          {missedCheckin ? (
            <p className="text-base font-semibold text-[#7A3205] bg-[#FFFAEB] border border-[#FEDF89] rounded-xl p-3.5">
              {t("elderly.morningPending")}
            </p>
          ) : pendingCheckin ? (
            <p className="text-base text-[#52605B]">
              {pickText(pendingCheckin.label, pendingCheckin.label_hi, lang)}
            </p>
          ) : (
            <p className="text-base font-semibold text-[#135A35]">{t("elderly.checkInDone")}</p>
          )}
          <div className="flex flex-col gap-2.5">
            <button
              type="button"
              onClick={() => handleQuickCheckIn("good")}
              className="w-full flex items-center justify-center gap-2.5 rounded-2xl bg-[#174C43] py-4 px-5 text-xl font-extrabold text-white hover:bg-[#103730]"
            >
              <CheckCircle2 className="w-6 h-6" />
              {t("elderly.checkInNow")}
            </button>
            <button
              type="button"
              onClick={() => handleQuickCheckIn("call_me")}
              className="w-full rounded-2xl border-2 border-[#D7E0DA] bg-[#F7F8F6] py-3 px-5 text-base font-bold text-[#202B29] hover:bg-[#E8F0EB]"
            >
              {t("elderly.needCall")}
            </button>
          </div>
        </div>

        <div className="elderly-card p-6 space-y-4 flex flex-col justify-between">
          <div className="space-y-2">
            <h2 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2.5">
              <Users className="w-7 h-7 text-[#174C43]" />
              {t("elderly.contactFamily")}
            </h2>
            <p className="text-base text-[#52605B]">
              {profile?.primary_contact_name
                ? lang === "hi"
                  ? `${profile.primary_contact_name} से तुरंत बात करें।`
                  : `Reach ${profile.primary_contact_name} quickly.`
                : lang === "hi"
                ? "परिवार से संपर्क करें।"
                : "View your saved family contacts."}
            </p>
          </div>
          <div className="flex flex-col gap-2.5">
            <button
              type="button"
              onClick={() =>
                openAssistant(lang === "hi" ? "मेरी बेटी को फोन लगाओ" : "Call my daughter")
              }
              className="w-full flex items-center justify-center gap-2.5 rounded-2xl bg-[#397C70] py-4 px-5 text-xl font-extrabold text-white hover:bg-[#2F685E]"
            >
              <Phone className="w-6 h-6" />
              {t("elderly.callDaughter")}
            </button>
            <button
              type="button"
              onClick={() => navigate("/app/family")}
              className="w-full rounded-2xl border-2 border-[#D7E0DA] bg-[#F7F8F6] py-3 px-5 text-base font-bold text-[#174C43] hover:bg-[#E8F0EB]"
            >
              {lang === "hi" ? "सभी संपर्क देखें" : "View All Family Contacts"}
            </button>
          </div>
        </div>
      </section>

      {/* 6. Doctor Appointment */}
      <section className="elderly-card p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-5">
        <div className="flex items-start gap-4">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-[#E8F0EB] text-[#174C43]">
            <Stethoscope className="w-8 h-8" />
          </div>
          <div>
            <div className="text-sm font-bold text-[#52605B]">{t("elderly.familyDoctor")}</div>
            <div className="text-2xl font-extrabold text-[#202B29]">
              {profile?.family_doctor?.full_name || (lang === "hi" ? "डॉक्टर चुनें" : "Your Doctor")}
            </div>
            {profile?.family_doctor?.specialization && (
              <div className="text-sm text-[#52605B]">{profile.family_doctor.specialization}</div>
            )}
            {nextAppointment ? (
              <div className="mt-2 inline-flex items-center rounded-full bg-[#E8F0EB] border border-[#174C43]/30 px-3.5 py-1 text-sm font-bold text-[#174C43]">
                {t("elderly.upcomingAppointment")}: {nextAppointment.scheduled_date} ·{" "}
                {nextAppointment.scheduled_time}
              </div>
            ) : (
              <div className="mt-1 text-base text-[#52605B]">{t("elderly.noAppointment")}</div>
            )}
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3 shrink-0">
          {profile?.family_doctor?.phone && (
            <button
              type="button"
              onClick={() =>
                openAssistant(lang === "hi" ? "डॉक्टर को फोन लगाओ" : "Call my family doctor")
              }
              className="inline-flex items-center justify-center gap-2 rounded-2xl border-2 border-[#174C43] bg-white px-5 py-3.5 text-base font-bold text-[#174C43] hover:bg-[#E8F0EB]"
            >
              <Phone className="w-5 h-5" />
              {t("elderly.callDoctor")}
            </button>
          )}
          <button
            type="button"
            onClick={() => navigate("/app/appointments")}
            className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#174C43] px-5 py-3.5 text-base font-bold text-white hover:bg-[#103730]"
          >
            <CalendarDays className="w-5 h-5" />
            {lang === "hi" ? "खाली समय देखें और बुक करें" : "Check Availability & Book"}
          </button>
        </div>
      </section>

      {/* Private Elderly-Only Demo SMS / OTP Inbox */}
      <section id="otp-inbox" className="elderly-card p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-extrabold text-[#174C43] flex items-center gap-2">
              <MessageSquare className="w-6 h-6" />
              {t("elderly.otpInboxTitle")}
            </h2>
            <p className="text-sm text-[#52605B] mt-0.5">{t("elderly.otpInboxSub")}</p>
          </div>
          <span className="rounded-full bg-[#E8F0EB] border border-[#174C43]/30 px-3 py-1 text-xs font-bold text-[#174C43]">
            {lang === "hi" ? "केवल आपके लिए" : "Private · Only You"}
          </span>
        </div>

        <div className="space-y-3">
          {smsInbox.map((msg) => {
            const body = lang === "hi" ? msg.body_hi : msg.body_en;
            const otp =
              msg.is_otp && !msg.body_en.includes("[SUPERSEDED]")
                ? extractOtpFromSms(msg.body_en)
                : null;
            return (
              <div
                key={msg.id}
                className={`rounded-2xl border-2 p-4 ${
                  otp ? "bg-[#E8F0EB] border-[#174C43]" : "bg-[#F7F8F6] border-[#E1E6E2]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#52605B] mb-1">
                  <span className="font-bold text-[#174C43]">
                    {msg.sender_label} · {msg.phone_masked}
                  </span>
                  <span>{formatDateTime(msg.created_at, lang)}</span>
                </div>
                <p className="text-base font-medium text-[#202B29] leading-relaxed">{body}</p>
                {otp && msg.task_id && (
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <span className="rounded-xl bg-white border-2 border-[#174C43] px-4 py-1.5 text-2xl font-extrabold tracking-[0.2em] text-[#174C43]">
                      {otp}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setOtpInputs((prev) => ({ ...prev, [msg.task_id!]: otp }));
                        document.getElementById("today-tasks")?.scrollIntoView({ behavior: "smooth" });
                      }}
                      className="rounded-xl bg-[#174C43] px-4 py-2.5 text-sm font-bold text-white hover:bg-[#103730]"
                    >
                      {lang === "hi" ? "यह कोड ऊपर भरें" : "Use this code above"}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
