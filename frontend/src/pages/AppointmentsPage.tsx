import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  Clock,
  Phone,
  Stethoscope,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { formatTelHref } from "@/lib/utils";
import type { Appointment, DoctorConflictCheck } from "@/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export function AppointmentsPage() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const { showToast } = useToast();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  const [doctors, setDoctors] = useState<any[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [doctorId, setDoctorId] = useState<number>(0);
  const [date, setDate] = useState(tomorrow);
  const [slots, setSlots] = useState<
    Array<{ time: string; available: boolean; conflict_label?: string }>
  >([]);
  const [selectedTime, setSelectedTime] = useState("10:30");
  const [customTime, setCustomTime] = useState("");
  const [conflictCheck, setConflictCheck] = useState<DoctorConflictCheck | null>(null);
  const [checkingConflict, setCheckingConflict] = useState(false);
  const [reason, setReason] = useState("");
  const [booking, setBooking] = useState(false);

  const load = useCallback(async () => {
    try {
      const [docs, appts] = await Promise.all([
        apiRequest<any[]>("/api/appointments/doctors"),
        apiRequest<Appointment[]>("/api/appointments"),
      ]);
      setDoctors(docs);
      setAppointments(appts);
      if (docs.length > 0 && !doctorId) {
        setDoctorId(docs[0].id);
      }
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast, doctorId]);

  useEffect(() => {
    load();
  }, [load]);

  const effectiveTime = customTime.trim() || selectedTime;

  const refreshAvailability = useCallback(async () => {
    if (!doctorId || !date) return;
    try {
      const res = await apiRequest<{
        slots: Array<{ time: string; available: boolean; conflict_label?: string }>;
      }>(`/api/appointments/availability?doctor_id=${doctorId}&date=${date}`);
      setSlots(res.slots);
    } catch {
      // ignore
    }
  }, [doctorId, date]);

  useEffect(() => {
    refreshAvailability();
  }, [refreshAvailability, appointments.length]);

  // Real-time Doctor Availability & Conflict Check FIRST before booking!
  useEffect(() => {
    if (!doctorId || !date || !effectiveTime) {
      setConflictCheck(null);
      return;
    }
    let cancelled = false;
    setCheckingConflict(true);
    apiRequest<DoctorConflictCheck>(
      `/api/appointments/check-conflict?doctor_id=${doctorId}&date=${encodeURIComponent(
        date
      )}&time=${encodeURIComponent(effectiveTime)}`
    )
      .then((res) => {
        if (!cancelled) setConflictCheck(res);
      })
      .catch(() => {
        if (!cancelled) setConflictCheck(null);
      })
      .finally(() => {
        if (!cancelled) setCheckingConflict(false);
      });
    return () => {
      cancelled = true;
    };
  }, [doctorId, date, effectiveTime, appointments.length]);

  const handleBook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveTime) {
      showToast(
        lang === "hi" ? "कृपया पहले समय चुनें।" : "Please pick a time first.",
        "error"
      );
      return;
    }
    setBooking(true);
    try {
      // Always re-verify availability FIRST right before booking!
      const check = await apiRequest<DoctorConflictCheck>(
        `/api/appointments/check-conflict?doctor_id=${doctorId}&date=${encodeURIComponent(
          date
        )}&time=${encodeURIComponent(effectiveTime)}`
      );
      setConflictCheck(check);
      if (!check.is_free) {
        showToast(
          lang === "hi" ? check.message_hi || check.message : check.message_en || check.message,
          "error"
        );
        return;
      }

      await apiRequest("/api/appointments", {
        method: "POST",
        body: JSON.stringify({
          doctor_id: doctorId,
          scheduled_date: date,
          scheduled_time: effectiveTime,
          reason,
        }),
      });
      showToast(t("appointments.bookedSuccess"), "success");
      setReason("");
      await load();
      await refreshAvailability();
    } catch (err: any) {
      showToast(err.message, "error");
      await refreshAvailability();
    } finally {
      setBooking(false);
    }
  };

  const handleCancel = async (id: number) => {
    try {
      await apiRequest(`/api/appointments/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "Cancelled" }),
      });
      showToast(
        lang === "hi" ? "अपॉइंटमेंट रद्द कर दी गई।" : "Appointment cancelled.",
        "info"
      );
      load();
    } catch (e: any) {
      showToast(e.message, "error");
    }
  };

  const activeDoc = doctors.find((d) => d.id === doctorId) || doctors[0];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold text-[#174C43]">
          {t("appointments.title")}
        </h1>
        <p className="text-base text-[#52605B] mt-1">
          {lang === "hi"
            ? "बुकिंग करने से पहले हम जांचते हैं कि डॉक्टर उस समय खाली हैं या नहीं।"
            : "Before booking, we always check whether the doctor is free or already has another appointment."}
        </p>
      </div>

      {/* Doctor Profile Card */}
      {activeDoc && (
        <div className="elderly-card p-6 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-[#E8F0EB] text-[#174C43]">
              <Stethoscope className="w-8 h-8" />
            </div>
            <div>
              <h2 className="text-2xl font-extrabold text-[#202B29]">{activeDoc.full_name}</h2>
              <div className="text-base text-[#52605B]">{activeDoc.specialization}</div>
              <div className="text-sm text-[#52605B] mt-0.5">{activeDoc.availability}</div>
            </div>
          </div>
          {activeDoc.phone && (
            <a
              href={formatTelHref(activeDoc.phone)}
              className="inline-flex items-center gap-2 rounded-2xl border-2 border-[#174C43] bg-[#E8F0EB] px-5 py-3 text-base font-bold text-[#174C43] hover:bg-[#DCE7E0]"
            >
              <Phone className="w-5 h-5" />
              {activeDoc.phone}
            </a>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Booking Form with Live Conflict Checking */}
        {(user?.role === "elderly" || user?.role === "family" || user?.role === "admin") && (
          <form onSubmit={handleBook} className="lg:col-span-6 elderly-card p-6 space-y-5">
            <h2 className="font-extrabold text-xl text-[#202B29] flex items-center gap-2">
              <CalendarDays className="w-6 h-6 text-[#174C43]" />
              {t("appointments.bookTitle")}
            </h2>

            {doctors.length > 1 && (
              <div>
                <label className="block text-base font-bold text-[#202B29] mb-1.5">
                  {lang === "hi" ? "डॉक्टर चुनें" : "Select Doctor"}
                </label>
                <select
                  value={doctorId}
                  onChange={(e) => setDoctorId(Number(e.target.value))}
                  className="w-full rounded-2xl border-2 border-[#D7E0DA] bg-white px-4 py-3 text-base"
                >
                  {doctors.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.full_name} — {d.specialization}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="block text-base font-bold text-[#202B29] mb-1.5">
                {t("appointments.selectDate")}
              </label>
              <input
                type="date"
                required
                min={new Date().toISOString().slice(0, 10)}
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="w-full rounded-2xl border-2 border-[#D7E0DA] px-4 py-3 text-lg font-medium"
              />
            </div>

            <div>
              <label className="block text-base font-bold text-[#202B29] mb-2">
                {t("appointments.selectTime")}
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {slots.map((s) => {
                  const isSelected = !customTime && selectedTime === s.time;
                  return (
                    <button
                      key={s.time}
                      type="button"
                      onClick={() => {
                        setCustomTime("");
                        setSelectedTime(s.time);
                      }}
                      className={`rounded-2xl border-2 py-3 px-2 text-center transition-colors ${
                        !s.available
                          ? isSelected
                            ? "bg-[#FEF3F2] border-[#B42318] text-[#B42318]"
                            : "bg-[#F4F5F3] border-[#D7E0DA] text-[#74817C] hover:border-[#B42318]"
                          : isSelected
                          ? "bg-[#174C43] border-[#174C43] text-white"
                          : "bg-white border-[#D7E0DA] text-[#202B29] hover:border-[#174C43]"
                      }`}
                    >
                      <div className="text-base font-extrabold">{s.time}</div>
                      <div className="text-[11px] font-bold mt-0.5">
                        {s.available
                          ? lang === "hi"
                            ? "✓ खाली"
                            : "✓ Free"
                          : lang === "hi"
                          ? "✗ बुक है"
                          : "✗ Booked"}
                      </div>
                    </button>
                  );
                })}
              </div>

              <div className="mt-3">
                <label className="block text-sm font-semibold text-[#52605B] mb-1">
                  {lang === "hi"
                    ? "या अपनी पसंद का समय जांचें:"
                    : "Or check a custom time:"}
                </label>
                <div className="flex items-center gap-2">
                  <Clock className="w-5 h-5 text-[#174C43]" />
                  <input
                    type="time"
                    value={customTime}
                    onChange={(e) => setCustomTime(e.target.value)}
                    className="rounded-xl border-2 border-[#D7E0DA] px-3 py-2 text-base"
                  />
                  {customTime && (
                    <button
                      type="button"
                      onClick={() => setCustomTime("")}
                      className="text-xs font-bold text-[#174C43] hover:underline"
                    >
                      {lang === "hi" ? "हटाएँ" : "Clear"}
                    </button>
                  )}
                </div>
              </div>
            </div>

            {/* LIVE AVAILABILITY & CONFLICT CHECK RESULT */}
            <div
              role="status"
              className={`rounded-2xl border-2 p-4 space-y-2.5 ${
                checkingConflict
                  ? "bg-[#F7F8F6] border-[#D7E0DA] text-[#52605B]"
                  : conflictCheck?.is_free
                  ? "bg-[#E8F0EB] border-[#174C43] text-[#174C43]"
                  : conflictCheck
                  ? "bg-[#FEF3F2] border-[#B42318] text-[#7A1B13]"
                  : "bg-[#F7F8F6] border-[#D7E0DA] text-[#52605B]"
              }`}
            >
              {checkingConflict ? (
                <div className="text-base font-bold">
                  {lang === "hi"
                    ? "जांचा जा रहा है कि डॉक्टर खाली हैं या नहीं..."
                    : "Checking whether the doctor is free..."}
                </div>
              ) : conflictCheck?.is_free ? (
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="w-6 h-6 shrink-0 mt-0.5" />
                  <div className="text-base font-bold">
                    {lang === "hi"
                      ? conflictCheck.message_hi || conflictCheck.message
                      : conflictCheck.message_en || conflictCheck.message}
                  </div>
                </div>
              ) : conflictCheck ? (
                <>
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle className="w-6 h-6 shrink-0 mt-0.5 text-[#B42318]" />
                    <div className="text-base font-bold">
                      {lang === "hi"
                        ? conflictCheck.message_hi || conflictCheck.message
                        : conflictCheck.message_en || conflictCheck.message}
                    </div>
                  </div>
                  {conflictCheck.next_available_slots.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <span className="text-xs font-bold">
                        {lang === "hi" ? "खाली समय चुनें:" : "Pick a free time:"}
                      </span>
                      {conflictCheck.next_available_slots.map((slot) => (
                        <button
                          key={slot}
                          type="button"
                          onClick={() => {
                            if (conflictCheck.next_available_date) {
                              setDate(conflictCheck.next_available_date);
                            }
                            setCustomTime("");
                            setSelectedTime(slot);
                          }}
                          className="rounded-xl bg-white border-2 border-[#174C43] px-3 py-1.5 text-sm font-bold text-[#174C43]"
                        >
                          {slot}
                        </button>
                      ))}
                    </div>
                  )}
                </>
              ) : null}
            </div>

            <div>
              <label className="block text-base font-bold text-[#202B29] mb-1.5">
                {t("appointments.reason")}
              </label>
              <textarea
                required
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={
                  lang === "hi"
                    ? "जैसे: बीपी की जांच, घुटने के दर्द के लिए..."
                    : "e.g., Routine BP check, knee pain follow-up..."
                }
                className="w-full rounded-2xl border-2 border-[#D7E0DA] px-4 py-3 text-base"
              />
            </div>

            <button
              type="submit"
              disabled={booking || checkingConflict || !conflictCheck?.is_free}
              className="w-full rounded-2xl bg-[#174C43] py-4 text-lg font-extrabold text-white hover:bg-[#103730] disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {booking
                ? t("common.loading")
                : conflictCheck && !conflictCheck.is_free
                ? lang === "hi"
                  ? "डॉक्टर व्यस्त हैं — दूसरा समय चुनें"
                  : "Doctor Busy — Choose Another Slot"
                : t("appointments.confirmBooking")}
            </button>
          </form>
        )}

        {/* Existing Appointments List */}
        <div className="lg:col-span-6 elderly-card p-6 space-y-4">
          <h2 className="font-extrabold text-xl text-[#202B29]">
            {lang === "hi" ? "तय की गई अपॉइंटमेंट" : "Scheduled Appointments"}
          </h2>
          {appointments.length === 0 ? (
            <p className="text-base text-[#52605B]">
              {lang === "hi" ? "अभी कोई अपॉइंटमेंट नहीं है।" : "No appointments scheduled yet."}
            </p>
          ) : (
            <div className="space-y-3">
              {appointments.map((a) => (
                <div key={a.id} className="rounded-2xl border-2 border-[#E1E6E2] p-4 space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-extrabold text-base text-[#202B29]">
                      {a.scheduled_date} · {a.scheduled_time}
                    </div>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className="text-base font-semibold text-[#174C43]">{a.doctor_name}</div>
                  <div className="text-sm text-[#52605B]">{a.reason}</div>
                  {a.doctor_notes && (
                    <div className="text-sm text-[#174C43] bg-[#E8F0EB] rounded-xl px-3 py-2">
                      {a.doctor_notes}
                    </div>
                  )}
                  {a.status !== "Cancelled" && a.status !== "Completed" && (
                    <button
                      type="button"
                      onClick={() => handleCancel(a.id)}
                      className="text-sm font-bold text-[#B42318] hover:underline pt-1"
                    >
                      {lang === "hi" ? "अपॉइंटमेंट रद्द करें" : "Cancel Appointment"}
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
