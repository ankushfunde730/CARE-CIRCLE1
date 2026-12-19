import { useCallback, useEffect, useState } from "react";
import { CalendarDays, CheckCircle2, Stethoscope } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/context/ToastContext";
import type { Appointment, ElderlyProfile } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export function DoctorDashboard() {
  const { showToast } = useToast();
  const [profile, setProfile] = useState<ElderlyProfile | null>(null);
  const [appointments, setAppointments] = useState<Appointment[]>([]);

  const load = useCallback(async () => {
    try {
      const [p, a] = await Promise.all([
        apiRequest<ElderlyProfile>("/api/care-circle/profile"),
        apiRequest<Appointment[]>("/api/appointments"),
      ]);
      setProfile(p);
      setAppointments(a);
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const updateStatus = async (id: number, status: string) => {
    try {
      await apiRequest(`/api/appointments/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      showToast(`Appointment marked ${status}.`, "success");
      load();
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#202B29]">Physician Dashboard</h1>
        <p className="text-sm text-[#52605B]">
          Authorised clinical access for {profile?.display_name || "Resident"} (audited per Privacy & Consent policy).
        </p>
      </div>

      {profile && (
        <div className="surface-card p-6 space-y-3">
          <div className="flex items-center gap-2.5 text-[#174C43] font-bold">
            <Stethoscope className="w-5 h-5" />
            Consented Patient Summary — {profile.display_name} ({profile.age} yrs, {profile.city})
          </div>
          <p className="text-sm text-[#52605B] leading-relaxed">
            {profile.medical_notes || "Medical notes restricted."}
          </p>
          <div className="text-xs text-[#74817C]">
            Primary Family Contact: {profile.primary_contact_name} ({profile.primary_contact_phone})
          </div>
        </div>
      )}

      <div className="surface-card p-6 space-y-4">
        <h2 className="font-bold text-base text-[#202B29] flex items-center gap-2">
          <CalendarDays className="w-5 h-5 text-[#174C43]" />
          Scheduled Appointments
        </h2>
        <div className="space-y-3">
          {appointments.map((a) => (
            <div key={a.id} className="rounded-xl border border-[#E1E6E2] p-4 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="font-bold text-sm text-[#202B29]">
                  {a.scheduled_date} · {a.scheduled_time} — {a.elderly_name}
                </div>
                <div className="text-xs text-[#52605B] mt-0.5">{a.reason}</div>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={a.status} />
                {a.status !== "Completed" && a.status !== "Cancelled" && (
                  <button
                    onClick={() => updateStatus(a.id, "Completed")}
                    className="inline-flex items-center gap-1 rounded-lg bg-[#174C43] px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Mark Completed
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
