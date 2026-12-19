import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, KeyRound, MessageSquare, ShieldCheck, X } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { extractOtpFromSms, formatDateTime, pickText } from "@/lib/utils";
import type { CareTask, SimulatedSMS } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { CaregiverDashboard } from "./CaregiverDashboard";

export function TasksPage() {
  const { user, lastEventTick } = useAuth();
  const { t, i18n } = useTranslation();
  const { showToast } = useToast();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [tasks, setTasks] = useState<CareTask[]>([]);
  const [smsInbox, setSmsInbox] = useState<SimulatedSMS[]>([]);
  const [otpInputs, setOtpInputs] = useState<Record<number, string>>({});
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [altTask, setAltTask] = useState<CareTask | null>(null);
  const [altReason, setAltReason] = useState("");
  const [altMethod, setAltMethod] = useState("phone_confirmed_by_family");

  const load = useCallback(async () => {
    try {
      const list = await apiRequest<CareTask[]>("/api/tasks");
      setTasks(list);
      if (user?.role === "elderly") {
        const inbox = await apiRequest<SimulatedSMS[]>("/api/notifications/sms-inbox");
        setSmsInbox(inbox);
      }
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast, user?.role]);

  useEffect(() => {
    if (user?.role === "family" || user?.role === "admin" || user?.role === "elderly") {
      load();
    }
  }, [user, load, lastEventTick]);

  if (user?.role === "neighbour" || user?.role === "caregiver") {
    return <CaregiverDashboard />;
  }

  const handleVerifyOtp = async (taskId: number) => {
    const code = (otpInputs[taskId] || "").trim();
    if (!/^\d{6}$/.test(code)) {
      showToast(
        lang === "hi" ? "कृपया 6 अंकों का सही कोड डालें।" : "Please enter a valid 6-digit code.",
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
          ? "काम की पुष्टि हो गई! परिवार को बता दिया गया है।"
          : "Visit confirmed and completed! Family has been notified.",
        "success"
      );
      setOtpInputs((p) => ({ ...p, [taskId]: "" }));
      load();
    } catch (e: any) {
      showToast(e.message, "error");
      load();
    } finally {
      setVerifyingId(null);
    }
  };

  if (user?.role === "elderly") {
    const visibleTasks = tasks.filter((tk) => tk.status !== "Cancelled");
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-extrabold text-[#174C43]">{t("elderly.myDailyTasks")}</h1>
          <p className="text-lg text-[#52605B] mt-1">
            {lang === "hi"
              ? "यहाँ आज के सभी काम और उनकी स्थिति देख सकते हैं।"
              : "See your scheduled visits and confirm completed visits using your 6-digit code."}
          </p>
        </div>

        <div className="space-y-4">
          {visibleTasks.map((tk) => {
            const needsOtp =
              tk.status === "Awaiting Verification" || tk.status === "Verification Failed";
            return (
              <div
                key={tk.id}
                className={`elderly-card p-6 space-y-3 ${
                  needsOtp
                    ? "bg-[#FFFAEB] border-[#FEDF89]"
                    : tk.status === "Verified Completed"
                    ? "bg-[#E8F0EB] border-[#B7DFC2]"
                    : ""
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-2xl font-bold text-[#202B29]">
                    {pickText(tk.title, tk.title_hi, lang)}
                  </div>
                  <StatusBadge status={tk.status} className="text-sm px-3.5 py-1" />
                </div>
                <p className="text-base text-[#52605B]">
                  {pickText(tk.description, tk.description_hi, lang)}
                </p>
                <div className="text-base font-semibold text-[#174C43]">
                  {tk.assigned_to_name} · {formatDateTime(tk.scheduled_at, lang)}
                </div>
                {needsOtp && (
                  <div className="pt-3 border-t border-[#FEDF89] flex flex-col sm:flex-row gap-3">
                    <input
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      value={otpInputs[tk.id] || ""}
                      onChange={(e) =>
                        setOtpInputs((p) => ({ ...p, [tk.id]: e.target.value.replace(/\D/g, "") }))
                      }
                      placeholder="123456"
                      className="sm:w-48 rounded-2xl border-2 border-[#174C43] bg-white px-4 py-3 text-2xl font-bold tracking-[0.2em] text-center"
                    />
                    <button
                      type="button"
                      disabled={verifyingId === tk.id}
                      onClick={() => handleVerifyOtp(tk.id)}
                      className="rounded-2xl bg-[#174C43] px-6 py-3.5 text-lg font-extrabold text-white"
                    >
                      {verifyingId === tk.id ? t("common.loading") : t("elderly.confirmVisit")}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <section className="elderly-card p-6 space-y-3">
          <h2 className="text-xl font-extrabold text-[#174C43] flex items-center gap-2">
            <MessageSquare className="w-6 h-6" />
            {t("elderly.otpInboxTitle")}
          </h2>
          {smsInbox.map((msg) => {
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
                <p className="text-base text-[#202B29]">
                  {lang === "hi" ? msg.body_hi : msg.body_en}
                </p>
                {otp && msg.task_id && (
                  <button
                    type="button"
                    onClick={() => setOtpInputs((p) => ({ ...p, [msg.task_id!]: otp }))}
                    className="mt-2 rounded-xl bg-[#174C43] px-4 py-2 text-sm font-bold text-white"
                  >
                    {otp} — {lang === "hi" ? "कोड भरें" : "Use Code"}
                  </button>
                )}
              </div>
            );
          })}
        </section>
      </div>
    );
  }

  const handleAltVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!altTask) return;
    try {
      await apiRequest(`/api/tasks/${altTask.id}/alternative-verify`, {
        method: "POST",
        body: JSON.stringify({ reason: altReason, verification_method: altMethod }),
      });
      showToast("Audited alternative verification recorded.", "success");
      setAltTask(null);
      setAltReason("");
      load();
    } catch (err: any) {
      showToast(err.message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#202B29]">{t("nav.tasks")}</h1>
        <p className="text-sm text-[#52605B] mt-1">
          Every responsibility requires elderly OTP verification. Authorised family members may complete an audited alternative review only when the resident cannot enter the OTP.
        </p>
      </div>

      <div className="space-y-4">
        {tasks.map((tk) => (
          <div key={tk.id} className="surface-card p-5 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="text-base font-bold text-[#202B29]">
                  {pickText(tk.title, tk.title_hi, lang)}
                </div>
                <p className="text-sm text-[#52605B] mt-0.5">
                  {pickText(tk.description, tk.description_hi, lang)}
                </p>
                <div className="text-xs text-[#74817C] mt-1.5">
                  Assigned to <strong className="text-[#202B29]">{tk.assigned_to_name}</strong> ({tk.assigned_to_role}) · Due{" "}
                  {formatDateTime(tk.due_at, lang)}
                </div>
              </div>
              <StatusBadge status={tk.status} />
            </div>

            {tk.otp_status && (
              <div className="flex flex-wrap items-center gap-4 rounded-xl bg-[#F7F8F6] border border-[#E1E6E2] px-3.5 py-2 text-xs text-[#52605B]">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#174C43]">
                  <KeyRound className="w-3.5 h-3.5" />
                  OTP Metadata (code hidden)
                </span>
                <span>Attempts: {tk.otp_status.attempts}/{tk.otp_status.max_attempts}</span>
                <span>Resends: {tk.otp_status.resend_count}</span>
                <span>Expired: {tk.otp_status.is_expired ? "Yes" : "No"}</span>
                <span>Used: {tk.otp_status.is_used ? "Yes" : "No"}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#E1E6E2]">
              <div className="text-xs text-[#52605B]">
                {tk.verification_method === "otp_verified" && (
                  <span className="inline-flex items-center gap-1 font-semibold text-[#135A35]">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verified via elderly OTP by {tk.verified_by_name}
                  </span>
                )}
                {tk.verification_method === "family_audited_override" && (
                  <span className="inline-flex items-center gap-1 font-semibold text-[#B54708]">
                    <ShieldCheck className="w-3.5 h-3.5" />
                    Audited family override: {tk.alternative_reason}
                  </span>
                )}
              </div>

              {["Awaiting Verification", "Verification Failed", "Overdue"].includes(tk.status) && (
                <button
                  onClick={() => setAltTask(tk)}
                  className="rounded-xl border border-[#174C43] bg-[#E8F0EB] px-3.5 py-1.5 text-xs font-semibold text-[#174C43] hover:bg-[#DCE7E0]"
                >
                  Audited Family Review
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {altTask && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white border border-[#E1E6E2] shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4 border-b border-[#E1E6E2]">
              <h3 className="font-bold text-base text-[#202B29]">Audited Alternative Verification</h3>
              <button onClick={() => setAltTask(null)}><X className="w-5 h-5 text-[#74817C]" /></button>
            </div>
            <form onSubmit={handleAltVerify} className="p-5 space-y-4">
              <p className="text-xs text-[#52605B]">
                Task: <strong>{altTask.title}</strong>. This action is permanently logged in the audit trail.
              </p>
              <div>
                <label className="block text-xs font-semibold text-[#52605B] mb-1">
                  Verification Method
                </label>
                <select
                  value={altMethod}
                  onChange={(e) => setAltMethod(e.target.value)}
                  className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-sm bg-white"
                >
                  <option value="phone_confirmed_by_family">Spoke to resident by phone</option>
                  <option value="in_person_family_check">Family confirmed in person</option>
                  <option value="photo_or_call_confirmed">Video call confirmation</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#52605B] mb-1">
                  Audit Reason (Required)
                </label>
                <textarea
                  required
                  minLength={5}
                  rows={3}
                  value={altReason}
                  onChange={(e) => setAltReason(e.target.value)}
                  className="w-full rounded-xl border border-[#D4DCD7] px-3 py-2 text-sm"
                  placeholder="Explain why OTP could not be entered and how you confirmed completion..."
                />
              </div>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setAltTask(null)} className="rounded-xl border border-[#D4DCD7] px-4 py-2 text-sm">
                  Cancel
                </button>
                <button type="submit" className="rounded-xl bg-[#174C43] px-4 py-2 text-sm font-semibold text-white">
                  Confirm Audited Completion
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
