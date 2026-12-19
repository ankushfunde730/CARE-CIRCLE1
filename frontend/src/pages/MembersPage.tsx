import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Lock, ShieldCheck, Users } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import type { CareMember } from "@/types";

export function MembersPage() {
  const { t } = useTranslation();
  const { showToast } = useToast();
  const [members, setMembers] = useState<CareMember[]>([]);

  const load = useCallback(async () => {
    try {
      const list = await apiRequest<CareMember[]>("/api/care-circle/members");
      setMembers(list);
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const togglePerm = async (m: CareMember, key: keyof NonNullable<CareMember["permissions"]>) => {
    if (!m.permissions) return;
    const next = {
      ...m.permissions,
      [key]: !m.permissions[key],
    };
    try {
      await apiRequest(`/api/care-circle/consents/${m.id}`, {
        method: "PUT",
        body: JSON.stringify(next),
      });
      showToast(`Permissions updated for ${m.full_name}.`, "success");
      load();
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#202B29] flex items-center gap-2">
          <Users className="w-6 h-6 text-[#174C43]" />
          {t("nav.members")}
        </h1>
        <p className="text-sm text-[#52605B] mt-1">
          Role-based members and consent permissions. Neighbours are hard-blocked from private medical records by the Privacy & Consent Agent.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {members.map((m) => (
          <div key={m.id} className="surface-card p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-bold text-base text-[#202B29]">{m.full_name}</div>
                <div className="text-xs text-[#52605B]">{m.relationship_label}</div>
                {m.phone && <div className="text-xs font-mono text-[#174C43] mt-1">{m.phone}</div>}
                <div className="text-[11px] text-[#74817C] mt-1">{m.availability}</div>
              </div>
              <span className="rounded-full bg-[#E8F0EB] border border-[#C5D8CD] px-2.5 py-1 text-[11px] font-bold text-[#174C43] uppercase">
                {t(`roles.${m.role}`, { defaultValue: m.role })}
              </span>
            </div>

            <div className="flex items-center gap-4 text-xs text-[#52605B]">
              <span>Assigned tasks: <strong>{m.assigned_task_count}</strong></span>
              <span>Accepted/completed: <strong>{m.accepted_task_count}</strong></span>
            </div>

            {m.permissions && (
              <div className="pt-3 border-t border-[#E1E6E2] space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#74817C] flex items-center gap-1.5">
                  <ShieldCheck className="w-3.5 h-3.5 text-[#174C43]" />
                  Consent Permissions
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  {(
                    [
                      ["can_view_medical_notes", "Medical Notes"],
                      ["can_view_emergency_contacts", "Emergency Contacts"],
                      ["can_view_checkins", "Check-in History"],
                      ["can_receive_alerts", "Receive Alerts"],
                    ] as const
                  ).map(([key, label]) => {
                    const locked = m.role === "neighbour" && key === "can_view_medical_notes";
                    const checked = m.permissions![key];
                    return (
                      <button
                        key={key}
                        type="button"
                        disabled={locked}
                        onClick={() => togglePerm(m, key)}
                        className={`flex items-center justify-between rounded-lg border px-2.5 py-1.5 font-medium transition-colors ${
                          locked
                            ? "bg-[#FEF3F2] border-[#FECDCA] text-[#B42318] cursor-not-allowed"
                            : checked
                            ? "bg-[#E8F0EB] border-[#174C43]/40 text-[#174C43]"
                            : "bg-[#F7F8F6] border-[#E1E6E2] text-[#74817C]"
                        }`}
                      >
                        <span className="truncate">{label}</span>
                        {locked ? <Lock className="w-3 h-3 shrink-0" /> : <span>{checked ? "ON" : "OFF"}</span>}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
