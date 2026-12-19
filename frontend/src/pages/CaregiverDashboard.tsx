import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, KeyRound, Lock, Play, ShieldAlert, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { formatDateTime, pickText } from "@/lib/utils";
import type { CareTask } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export function CaregiverDashboard() {
  const { t, i18n } = useTranslation();
  const { user, lastEventTick } = useAuth();
  const { showToast } = useToast();
  const lang = i18n.language;

  const [tasks, setTasks] = useState<CareTask[]>([]);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [rejectId, setRejectId] = useState<number | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [cooldowns, setCooldowns] = useState<Record<number, number>>({});
  const [statusNotice, setStatusNotice] = useState<Record<number, string>>({});
  const [otpInputs, setOtpInputs] = useState<Record<number, string>>({});
  const [verifyingId, setVerifyingId] = useState<number | null>(null);

  const handleVerifyOtp = async (taskId: number) => {
    const code = (otpInputs[taskId] || "").trim();
    if (!/^\d{6}$/.test(code)) {
      showToast(
        lang === "hi"
          ? "कृपया 6 अंकों का सही ओटीपी डालें।"
          : "Please enter the valid 6-digit OTP shared by the resident.",
        "error"
      );
      return;
    }
    setVerifyingId(taskId);
    try {
      const res = await apiRequest<any>(`/api/tasks/${taskId}/verify-otp`, {
        method: "POST",
        body: JSON.stringify({ otp_code: code }),
      });
      showToast(
        res.message ||
          (lang === "hi"
            ? "ओटीपी सत्यापित! कार्य पूरा हो गया।"
            : "Verified & Completed! Task successfully verified."),
        "success"
      );
      setOtpInputs((prev) => ({ ...prev, [taskId]: "" }));
      setStatusNotice((prev) => {
        const next = { ...prev };
        delete next[taskId];
        return next;
      });
      loadTasks();
    } catch (e: any) {
      showToast(e.message, "error");
      loadTasks();
    } finally {
      setVerifyingId(null);
    }
  };

  // Live 1-second tick for 30-second OTP resend cooldowns
  useEffect(() => {
    const timer = setInterval(() => {
      setCooldowns((prev) => {
        let changed = false;
        const next: Record<number, number> = {};
        for (const [k, v] of Object.entries(prev)) {
          if (v > 0) {
            next[Number(k)] = v - 1;
            changed = true;
          }
        }
        return changed ? next : prev;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const loadTasks = useCallback(async () => {
    try {
      const list = await apiRequest<CareTask[]>("/api/tasks");
      setTasks(list);
      const nextCd: Record<number, number> = {};
      for (const tk of list) {
        const rem = (tk as any).otp_status?.resend_cooldown_remaining;
        if (typeof rem === "number" && rem > 0) {
          nextCd[tk.id] = rem;
        }
      }
      if (Object.keys(nextCd).length > 0) {
        setCooldowns((prev) => ({ ...prev, ...nextCd }));
      }
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks, lastEventTick]);

  const callAction = async (id: number, endpoint: string, body?: object, successMsg?: string) => {
    setBusyId(id);
    try {
      const res = await apiRequest<any>(`/api/tasks/${id}/${endpoint}`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      });
      const msg = res.message || successMsg || "Updated successfully.";
      showToast(msg, "success");
      if (endpoint === "request-verification" || endpoint === "resend-otp") {
        setStatusNotice((prev) => ({
          ...prev,
          [id]: res.message || "OTP sent successfully. Waiting for resident verification.",
        }));
        const cd = Number(res.resend_cooldown_seconds || 30);
        setCooldowns((prev) => ({ ...prev, [id]: cd }));
      }
      loadTasks();
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setBusyId(null);
    }
  };

  const activeTotal = tasks.filter((tk) => tk.status !== "Cancelled").length;
  const verifiedCount = tasks.filter((tk) => tk.status === "Verified Completed").length;
  const pendingVerifyCount = tasks.filter((tk) => tk.status === "Awaiting Verification").length;
  const progressPct = activeTotal > 0 ? Math.round((verifiedCount / activeTotal) * 100) : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-[#202B29]">
          {t("caregiver.title")}
        </h1>
        <p className="text-sm text-[#52605B] mt-1">{t("caregiver.subtitle")}</p>
      </div>

      {/* Explicit Privacy & OTP Enforcement Banner */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="flex items-start gap-3 rounded-2xl bg-[#E8F0EB] border border-[#C5D8CD] p-4 text-sm text-[#174C43]">
          <KeyRound className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{t("caregiver.otpPolicyNote")}</span>
        </div>
        <div className="flex items-start gap-3 rounded-2xl bg-[#F7F8F6] border border-[#E1E6E2] p-4 text-sm text-[#52605B]">
          <Lock className="w-5 h-5 shrink-0 mt-0.5 text-[#397C70]" />
          <span>
            {t("caregiver.medicalPrivacyNote")} (Assigned Neighbour:{" "}
            <strong>{user?.full_name}</strong>)
          </span>
        </div>
      </div>

      {/* Visit Verification Progress */}
      {activeTotal > 0 && (
        <div className="surface-card p-4 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="font-bold text-[#202B29]">
              {lang === "hi" ? "पड़ोसी विज़िट प्रगति" : "Neighbour Visit Progress"}
            </span>
            <span className="text-xs font-semibold text-[#52605B]">
              {verifiedCount}/{activeTotal}{" "}
              {lang === "hi" ? "सत्यापित और पूरे" : "Verified & Completed"}
              {pendingVerifyCount > 0 && (
                <span className="ml-2 text-[#B54708]">
                  · {pendingVerifyCount}{" "}
                  {lang === "hi" ? "पुष्टि बाकी" : "Pending Patient Verification"}
                </span>
              )}
            </span>
          </div>
          <div className="h-2.5 w-full rounded-full bg-[#E8F0EB] overflow-hidden">
            <div
              className="h-full rounded-full bg-[#174C43] transition-all"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>
      )}

      <div className="space-y-4">
        {tasks.map((tk) => (
          <div key={tk.id} className="surface-card p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-[#202B29]">
                  {pickText(tk.title, tk.title_hi, lang)}
                </h2>
                <p className="text-sm text-[#52605B] mt-1">
                  {pickText(tk.description, tk.description_hi, lang)}
                </p>
                <div className="text-xs text-[#74817C] mt-2">
                  Resident: <strong className="text-[#202B29]">{tk.elderly_name}</strong> · Scheduled:{" "}
                  {formatDateTime(tk.scheduled_at, lang)} · Due: {formatDateTime(tk.due_at, lang)}
                </div>
              </div>
              <StatusBadge status={tk.status} />
            </div>

            {tk.care_instructions && (
              <div className="rounded-xl bg-[#F7F8F6] border border-[#E1E6E2] px-4 py-2.5 text-xs text-[#52605B]">
                <strong>Instructions:</strong>{" "}
                {pickText(tk.care_instructions, tk.care_instructions_hi, lang)}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t border-[#E1E6E2]">
              {(tk.status === "Pending" || tk.status === "Overdue") && (
                <>
                  <button
                    disabled={busyId === tk.id}
                    onClick={() => callAction(tk.id, "accept", undefined, "Task accepted.")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-4 py-2 text-sm font-semibold text-white hover:bg-[#103730]"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    {t("caregiver.accept")}
                  </button>
                  {tk.status === "Pending" && (
                    <button
                      disabled={busyId === tk.id}
                      onClick={() => setRejectId(tk.id)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#FECDCA] bg-[#FEF3F2] px-4 py-2 text-sm font-semibold text-[#B42318]"
                    >
                      <XCircle className="w-4 h-4" />
                      {t("caregiver.reject")}
                    </button>
                  )}
                </>
              )}

              {tk.status === "Accepted" && (
                <button
                  disabled={busyId === tk.id}
                  onClick={() => callAction(tk.id, "start", undefined, "Task started.")}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#174C43] bg-white px-4 py-2 text-sm font-semibold text-[#174C43] hover:bg-[#E8F0EB]"
                >
                  <Play className="w-4 h-4" />
                  {t("caregiver.start")}
                </button>
              )}

              {["Pending", "Accepted", "In Progress", "Overdue"].includes(tk.status) && (
                <button
                  disabled={busyId === tk.id}
                  onClick={() =>
                    callAction(
                      tk.id,
                      "request-verification",
                      undefined,
                      "OTP sent successfully. Waiting for resident verification."
                    )
                  }
                  className="inline-flex items-center gap-2 rounded-xl bg-[#174C43] px-5 py-2.5 text-sm font-bold text-white hover:bg-[#103730] disabled:opacity-60"
                >
                  <KeyRound className="w-4 h-4" />
                  {busyId === tk.id ? t("common.loading") : t("caregiver.requestVerification")}
                </button>
              )}

              {(tk.status === "Awaiting Verification" || tk.status === "Verification Failed") && (
                <div className="flex flex-col gap-3 w-full">
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="inline-flex items-center gap-2 rounded-xl bg-[#FFFAEB] border border-[#FEDF89] px-3.5 py-2 text-xs font-semibold text-[#B54708]">
                      <ShieldAlert className="w-4 h-4" />
                      {tk.status === "Verification Failed"
                        ? lang === "hi"
                          ? "ओटीपी पुष्टि विफल — नया ओटीपी भेजें या सही ओटीपी डालें"
                          : "Verification failed — enter valid OTP or resend"
                        : t("caregiver.awaitingElder")}
                    </span>
                    <button
                      disabled={busyId === tk.id || (cooldowns[tk.id] || 0) > 0}
                      onClick={() => callAction(tk.id, "resend-otp")}
                      className="rounded-xl border border-[#D4DCD7] bg-white px-3.5 py-2 text-xs font-semibold text-[#174C43] hover:bg-[#E8F0EB] disabled:opacity-55"
                    >
                      {(cooldowns[tk.id] || 0) > 0
                        ? `${t("caregiver.resendOtp")} (${cooldowns[tk.id]}s)`
                        : t("caregiver.resendOtp")}
                    </button>
                  </div>

                  {statusNotice[tk.id] && (
                    <p className="text-xs font-medium text-[#174C43] bg-[#E8F0EB] border border-[#C5D8CD] rounded-xl px-3 py-2">
                      {statusNotice[tk.id]}
                    </p>
                  )}

                  {/* OTP Input Box for Neighbour to enter the OTP told by the elderly resident */}
                  <div className="rounded-2xl border-2 border-[#174C43]/30 bg-[#F7F8F6] p-4 space-y-2.5">
                    <label
                      htmlFor={`neighbour-otp-${tk.id}`}
                      className="block text-sm font-bold text-[#202B29]"
                    >
                      {lang === "hi"
                        ? "वरिष्ठ सदस्य से मिला 6 अंकों का ओटीपी यहाँ डालें:"
                        : "Enter the 6-digit OTP shared by the resident:"}
                    </label>
                    <div className="flex flex-col sm:flex-row gap-2.5">
                      <input
                        id={`neighbour-otp-${tk.id}`}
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
                        placeholder="6-digit OTP"
                        className="sm:w-60 rounded-xl border-2 border-[#174C43] bg-white px-4 py-2.5 text-lg font-bold tracking-[0.2em] text-center focus:outline-none focus:ring-2 focus:ring-[#174C43]/30"
                      />
                      <button
                        type="button"
                        disabled={verifyingId === tk.id}
                        onClick={() => handleVerifyOtp(tk.id)}
                        className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#174C43] px-5 py-2.5 text-sm font-extrabold text-white hover:bg-[#103730] disabled:opacity-60"
                      >
                        <KeyRound className="w-4 h-4" />
                        {verifyingId === tk.id
                          ? t("common.loading")
                          : lang === "hi"
                          ? "Verify OTP (पुष्टि करें)"
                          : "Verify OTP"}
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {tk.status === "Verified Completed" && (
                <div className="inline-flex items-center gap-2 rounded-full bg-[#E6F4EA] border border-[#B7DFC2] px-4 py-1.5 text-sm font-bold text-[#135A35]">
                  <CheckCircle2 className="w-4 h-4" />
                  {t("caregiver.verifiedDone")} · {formatDateTime(tk.completed_at, lang)}
                </div>
              )}
            </div>

            {rejectId === tk.id && (
              <div className="flex flex-wrap gap-2 pt-2">
                <input
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder={t("caregiver.rejectReason")}
                  className="flex-1 rounded-xl border border-[#D4DCD7] px-3 py-2 text-sm"
                />
                <button
                  onClick={async () => {
                    if (!rejectReason.trim()) return;
                    await callAction(tk.id, "reject", { reason: rejectReason });
                    setRejectId(null);
                    setRejectReason("");
                  }}
                  className="rounded-xl bg-[#B42318] px-4 py-2 text-sm font-semibold text-white"
                >
                  Confirm Decline
                </button>
                <button
                  onClick={() => setRejectId(null)}
                  className="rounded-xl border border-[#D4DCD7] px-4 py-2 text-sm"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
