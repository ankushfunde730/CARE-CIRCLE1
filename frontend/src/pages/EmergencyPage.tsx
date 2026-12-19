import React, { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertOctagon, Phone, RefreshCw, Save } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import type { Hospital } from "@/types";
import { HospitalMap } from "@/components/shared/HospitalMap";
import { EmergencyModal } from "@/components/emergency/EmergencyModal";

export function EmergencyPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { showToast } = useToast();

  const [contacts, setContacts] = useState<any>(null);
  const [city, setCity] = useState("Nagpur");
  const [searchingHosp, setSearchingHosp] = useState(false);
  const [hospitalsData, setHospitalsData] = useState<{
    hospitals: Hospital[];
    center?: { lat: number; lng: number };
    using_user_location?: boolean;
    note?: string;
    disclaimer?: string;
    retrieved_at?: string;
    source_mode?: string;
    city?: string;
  } | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [form, setForm] = useState({
    display_name: "",
    primary_contact_name: "",
    primary_contact_phone: "",
    secondary_contact_name: "",
    secondary_contact_phone: "",
    preferred_hospital: "",
    emergency_priority: "",
    medical_notes: "",
  });

  const load = useCallback(async () => {
    try {
      const [c, h] = await Promise.all([
        apiRequest<any>("/api/emergency/contacts"),
        apiRequest<any>("/api/research/hospitals", {
          method: "POST",
          body: JSON.stringify({ city: "Nagpur" }),
        }).catch(() => apiRequest<any>("/api/emergency/hospitals?city=Nagpur")),
      ]);
      setContacts(c);
      setHospitalsData(h);
      if (c.city) setCity(c.city);
      setForm({
        display_name: c.elderly_name || "",
        primary_contact_name: c.primary_contact_name || "",
        primary_contact_phone: c.primary_contact_phone || "",
        secondary_contact_name: c.secondary_contact_name || "",
        secondary_contact_phone: c.secondary_contact_phone || "",
        preferred_hospital: c.preferred_hospital || "",
        emergency_priority: c.emergency_priority || "",
        medical_notes: c.medical_notes || "",
      });
    } catch (e: any) {
      showToast(e.message, "error");
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/api/care-circle/profile", {
        method: "PUT",
        body: JSON.stringify(form),
      });
      showToast("Emergency contacts saved.", "success");
      load();
    } catch (err: any) {
      showToast(err.message, "error");
    }
  };

  const requestLocation = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        apiRequest(
          `/api/emergency/hospitals?city=Nagpur&lat=${pos.coords.latitude}&lng=${pos.coords.longitude}`
        )
          .then(setHospitalsData)
          .catch(() => {});
      },
      () => showToast("Permission denied — showing Nagpur hospitals.", "info")
    );
  };

  const handleOlostepHospitalSearch = async () => {
    setSearchingHosp(true);
    try {
      const res = await apiRequest<any>("/api/research/hospitals", {
        method: "POST",
        body: JSON.stringify({ city, force_refresh: true }),
      });
      setHospitalsData(res);
      showToast(
        res.source_mode === "olostep_live_search"
          ? `Live hospital search completed via Olostep for ${city}.`
          : `Olostep status: ${res.status} — showing verified fallback where available.`,
        res.source_mode === "olostep_live_search" ? "success" : "info"
      );
    } catch (e: any) {
      showToast(e.message, "error");
    } finally {
      setSearchingHosp(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#202B29]">{t("emergency.title")}</h1>
          <p className="text-sm text-[#52605B] mt-1">{t("emergency.subtitle")}</p>
        </div>
        <button
          onClick={() => setModalOpen(true)}
          className="inline-flex items-center gap-2 rounded-xl bg-[#B42318] px-5 py-2.5 text-sm font-bold text-white hover:bg-[#912018]"
        >
          <AlertOctagon className="w-4 h-4" />
          Open Emergency Call Screen (108)
        </button>
      </div>

      {contacts && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-2xl bg-[#FEF3F2] border border-[#FECDCA] p-5">
            <div className="text-xs font-semibold text-[#B42318] uppercase">Indian Ambulance</div>
            <div className="text-4xl font-black text-[#B42318] mt-1">108</div>
            <a
              href="tel:108"
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-[#B42318] px-3 py-1.5 text-xs font-bold text-white"
            >
              <Phone className="w-3.5 h-3.5" /> Dial 108
            </a>
          </div>
          <div className="surface-card p-5">
            <div className="text-xs font-semibold text-[#74817C] uppercase">Primary Contact</div>
            <div className="text-base font-bold text-[#202B29] mt-1">
              {contacts.primary_contact_name}
            </div>
            <div className="text-sm font-mono text-[#174C43] mt-0.5">
              {contacts.primary_contact_phone}
            </div>
          </div>
          <div className="surface-card p-5">
            <div className="text-xs font-semibold text-[#74817C] uppercase">Family Doctor</div>
            <div className="text-base font-bold text-[#202B29] mt-1">
              {contacts.family_doctor?.full_name}
            </div>
            <div className="text-sm font-mono text-[#174C43] mt-0.5">
              {contacts.family_doctor?.phone}
            </div>
          </div>
        </div>
      )}

      {/* Hospitals Map & Olostep Discovery */}
      {hospitalsData && (
        <div className="surface-card p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-bold text-lg text-[#202B29]">{t("emergency.findHospitals")}</h2>
              {hospitalsData.source_mode && (
                <p className="text-xs text-[#52605B]">
                  Source mode: <strong className="font-mono">{hospitalsData.source_mode}</strong>
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                placeholder="City (e.g. Nagpur)"
                className="w-36 rounded-xl border border-[#D4DCD7] px-3 py-1.5 text-sm"
              />
              <button
                type="button"
                disabled={searchingHosp}
                onClick={handleOlostepHospitalSearch}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-3.5 py-1.5 text-xs font-bold text-white hover:bg-[#103730] disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${searchingHosp ? "animate-spin" : ""}`} />
                {searchingHosp ? "Searching..." : "Search Live (Olostep)"}
              </button>
            </div>
          </div>
          <HospitalMap
            hospitals={hospitalsData.hospitals}
            center={hospitalsData.center}
            usingUserLocation={hospitalsData.using_user_location}
            onRequestLocation={requestLocation}
            note={hospitalsData.note}
            disclaimer={hospitalsData.disclaimer}
            retrievedAt={hospitalsData.retrieved_at}
            city={hospitalsData.city || city}
          />
        </div>
      )}

      {/* Emergency Contact Config (Family / Admin only) */}
      {(user?.role === "family" || user?.role === "admin") && (
        <form onSubmit={handleSave} className="surface-card p-6 space-y-4">
          <h2 className="font-bold text-lg text-[#202B29]">{t("emergency.configTitle")}</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Elderly Name</label>
              <input
                value={form.display_name}
                onChange={(e) => setForm((p) => ({ ...p, display_name: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Preferred Hospital</label>
              <input
                value={form.preferred_hospital}
                onChange={(e) => setForm((p) => ({ ...p, preferred_hospital: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Primary Contact Name</label>
              <input
                value={form.primary_contact_name}
                onChange={(e) => setForm((p) => ({ ...p, primary_contact_name: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Primary Contact Phone</label>
              <input
                value={form.primary_contact_phone}
                onChange={(e) => setForm((p) => ({ ...p, primary_contact_phone: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Secondary Contact Name</label>
              <input
                value={form.secondary_contact_name}
                onChange={(e) => setForm((p) => ({ ...p, secondary_contact_name: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Secondary Contact Phone</label>
              <input
                value={form.secondary_contact_phone}
                onChange={(e) => setForm((p) => ({ ...p, secondary_contact_phone: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-[#52605B] mb-1">Emergency Priority Order</label>
              <input
                value={form.emergency_priority}
                onChange={(e) => setForm((p) => ({ ...p, emergency_priority: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-[#52605B] mb-1">
                Emergency Medical Notes (Demo Only — hidden from neighbours)
              </label>
              <textarea
                rows={3}
                value={form.medical_notes}
                onChange={(e) => setForm((p) => ({ ...p, medical_notes: e.target.value }))}
                className="w-full rounded-xl border border-[#D4DCD7] px-3.5 py-2 text-sm"
              />
            </div>
          </div>
          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-xl bg-[#174C43] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#103730]"
          >
            <Save className="w-4 h-4" />
            {t("emergency.saveContacts")}
          </button>
        </form>
      )}

      <EmergencyModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
}
