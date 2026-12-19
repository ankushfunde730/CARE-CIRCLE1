import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, CheckCircle2, Info, UserCheck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { formatDateTime, pickText } from "@/lib/utils";
import type { CareAlert, CareMember } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export function AlertsPage() {
  const { t, i18n } = useTranslation();
  const { user, lastEventTick } = useAuth();
  const { showToast } = useToast();
  const lang = i18n.language;

  const [alerts, setAlerts] = useState<CareAlert[]>([]);
  const [members, setMembers] = useState<CareMember[]>([]);
  const [assignPick, setAssignPick] = useState<Record<number, number>>({});

  const load = useCallback(async () => {
    try {
      const [al, mem] = await Promise.all([
        apiRequest<CareAlert[]>("/api/alerts"),
        apiRequest<CareMember[]>("/api/care-circle/members"),
      ]);
      setAlerts(al);
      setMembers(mem.filter((m) => m.role === "family" || m.role === "caregiver"));
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load, lastEventTick]);

  const act = async (id: number, path: string, body: object) => {
    try {
      await apiRequest(`/api/alerts/${id}/${path}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      showToast("Alert updated.", "success");
      load();
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#202B29]">{t("alerts.title")}</h1>
        <p className="text-sm text-[#52605B] mt-1">{t("alerts.subtitle")}</p>
      </div>

      <div className="flex items-start gap-2.5 rounded-2xl bg-[#E8F0EB] border border-[#C5D8CD] px-4 py-3 text-sm text-[#174C43]">
        <Info className="w-5 h-5 shrink-0 mt-0.5" />
        <span>{t("alerts.notEmergencyNote")}</span>
      </div>

      <div className="space-y-4">
        {alerts.length === 0 ? (
          <div className="surface-card p-8 text-center text-sm text-[#74817C]">
            No alerts recorded right now.
          </div>
        ) : (
          alerts.map((al) => (
            <div key={al.id} className="surface-card p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <AlertTriangle
                    className={`w-5 h-5 shrink-0 mt-0.5 ${
                      al.level === "emergency"
                        ? "text-[#B42318]"
                        : al.level === "warning"
                        ? "text-[#B54708]"
                        : "text-[#397C70]"
                    }`}
                  />
                  <div>
                    <h2 className="font-bold text-base text-[#202B29]">
                      {pickText(al.title, al.title_hi, lang)}
                    </h2>
                    <p className="text-sm text-[#52605B] mt-0.5">
                      {pickText(al.message, al.message_hi, lang)}
                    </p>
                    {al.reason && (
                      <div className="text-xs text-[#74817C] mt-1.5">
                        <strong>{t("alerts.reasonLabel")}:</strong> {al.reason}
                      </div>
                    )}
                    <div className="text-[11px] text-[#74817C] mt-1">
                      {formatDateTime(al.created_at, lang)}
                      {al.assigned_followup_name && ` · Follow-up: ${al.assigned_followup_name}`}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={al.level} />
                  <StatusBadge status={al.status} />
                </div>
              </div>

              {al.status !== "resolved" && (user?.role === "family" || user?.role === "admin") && (
                <div className="flex flex-wrap items-center gap-2.5 pt-3 border-t border-[#E1E6E2]">
                  {al.status === "open" && (
                    <button
                      onClick={() => act(al.id, "acknowledge", {})}
                      className="rounded-xl border border-[#D4DCD7] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#202B29] hover:bg-[#F7F8F6]"
                    >
                      {t("alerts.acknowledge")}
                    </button>
                  )}

                  {members.length > 0 && (
                    <div className="inline-flex items-center gap-1.5">
                      <select
                        value={assignPick[al.id] || members[0].id}
                        onChange={(e) =>
                          setAssignPick((p) => ({ ...p, [al.id]: Number(e.target.value) }))
                        }
                        className="rounded-xl border border-[#D4DCD7] px-2.5 py-1.5 text-xs bg-white"
                      >
                        {members.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.full_name}
                          </option>
                        ))}
                      </select>
                      <button
                        onClick={() =>
                          act(al.id, "assign-followup", {
                            assigned_followup_id: assignPick[al.id] || members[0].id,
                            note: "Please check in and update status.",
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-xl border border-[#174C43] bg-[#E8F0EB] px-3 py-1.5 text-xs font-semibold text-[#174C43]"
                      >
                        <UserCheck className="w-3.5 h-3.5" />
                        {t("alerts.assignFollowUp")}
                      </button>
                    </div>
                  )}

                  <button
                    onClick={() =>
                      act(al.id, "resolve", { resolution_note: "Reviewed and resolved by family." })
                    }
                    className="inline-flex items-center gap-1 rounded-xl bg-[#174C43] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#103730]"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {t("alerts.resolve")}
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
