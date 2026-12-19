import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ExternalLink, Globe, MapPin, Phone, ShieldCheck } from "lucide-react";
import type { Hospital } from "@/types";
import { formatDateTime, formatTelHref, pickText } from "@/lib/utils";

interface HospitalMapProps {
  hospitals: Hospital[];
  center?: { lat: number; lng: number };
  usingUserLocation?: boolean;
  onRequestLocation?: () => void;
  note?: string;
  disclaimer?: string;
  retrievedAt?: string | null;
  sourceMode?: string | null;
  city?: string;
}

export function HospitalMap({
  hospitals,
  center = { lat: 21.1458, lng: 79.0882 },
  usingUserLocation = false,
  onRequestLocation,
  note,
  disclaimer,
  retrievedAt,
  city = "Nagpur",
}: HospitalMapProps) {
  const { t, i18n } = useTranslation();
  const [selected, setSelected] = useState<Hospital | null>(hospitals[0] || null);
  const lang = i18n.language === "hi" ? "hi" : "en";

  const withCoords = hospitals.filter(
    (h) => typeof h.lat === "number" && typeof h.lng === "number"
  );
  const active = selected || withCoords[0] || hospitals[0];
  const hasCoords =
    active && typeof active.lat === "number" && typeof active.lng === "number";
  const lat = hasCoords ? (active!.lat as number) : center.lat;
  const lng = hasCoords ? (active!.lng as number) : center.lng;
  const delta = 0.04;
  const osmEmbed = `https://www.openstreetmap.org/export/embed.html?bbox=${lng - delta}%2C${lat - delta}%2C${lng + delta}%2C${lat + delta}&layer=mapnik&marker=${lat}%2C${lng}`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm text-[#202B29] font-medium">
          <MapPin className="w-4 h-4 text-[#174C43]" />
          <span>
            {usingUserLocation
              ? lang === "hi"
                ? "आपकी अनुमति से आपकी लोकेशन उपयोग हो रही है"
                : "Using your current location (with permission)"
              : lang === "hi"
              ? `${city} — सार्वजनिक अस्पताल जानकारी`
              : `${city} — Published Hospital Information`}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {retrievedAt && (
            <span className="text-xs text-[#52605B]">
              {lang === "hi" ? "जानकारी का समय" : "Retrieved"}:{" "}
              {formatDateTime(retrievedAt, lang)}
            </span>
          )}
          {onRequestLocation && (
            <button
              type="button"
              onClick={onRequestLocation}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#D4DCD7] bg-white px-3 py-1.5 text-xs font-semibold text-[#174C43] hover:bg-[#E8F0EB]"
            >
              <MapPin className="w-3.5 h-3.5" />
              {t("emergency.useMyLocation")}
            </button>
          )}
        </div>
      </div>

      <div className={`grid grid-cols-1 ${withCoords.length > 0 ? "lg:grid-cols-5" : ""} gap-4`}>
        {withCoords.length > 0 && (
          <div className="lg:col-span-3 rounded-2xl overflow-hidden border border-[#E1E6E2] bg-white min-h-[300px]">
            <iframe
              title={`Nearby Hospitals Map (${city})`}
              src={osmEmbed}
              className="w-full h-[340px] border-0"
              loading="lazy"
            />
          </div>
        )}

        <div
          className={`${withCoords.length > 0 ? "lg:col-span-2 max-h-[340px] overflow-y-auto pr-1" : "grid grid-cols-1 md:grid-cols-2 gap-3"} space-y-2.5`}
        >
          {hospitals.map((h) => {
            const isSel = active?.id === h.id;
            return (
              <div
                key={h.id}
                onClick={() => setSelected(h)}
                className={`cursor-pointer rounded-2xl border-2 p-4 transition-colors ${
                  isSel
                    ? "bg-[#E8F0EB] border-[#174C43]"
                    : "bg-white border-[#E1E6E2] hover:border-[#397C70]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="font-bold text-base text-[#202B29]">
                    {pickText(h.name, h.name_hi, lang)}
                  </div>
                  {h.is_official && (
                    <span className="shrink-0 rounded-full bg-white border border-[#174C43]/30 px-2 py-0.5 text-[11px] font-bold text-[#174C43]">
                      {lang === "hi" ? "आधिकारिक" : "Official"}
                    </span>
                  )}
                </div>
                <div className="text-xs text-[#52605B] mt-1">{h.type}</div>
                <div className="text-sm text-[#202B29] mt-1.5">{h.address}</div>
                {h.missing_fields && h.missing_fields.length > 0 && !h.missing_fields.includes("live_web_refresh_pending") && (
                  <div className="text-xs text-[#7A3205] bg-[#FFFAEB] border border-[#FEDF89] rounded-lg px-2.5 py-1 mt-2">
                    {lang === "hi"
                      ? `कुछ जानकारी वेबसाइट अंश में नहीं मिली (${h.missing_fields.join(", ")})। आधिकारिक लिंक देखें।`
                      : `Missing in snippet: ${h.missing_fields.join(", ")}. Please check the official source link.`}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2 mt-3">
                  {h.phone ? (
                    <a
                      href={formatTelHref(h.phone)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#174C43] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#103730]"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Phone className="w-3.5 h-3.5" />
                      {h.phone}
                    </a>
                  ) : (
                    <span className="text-xs font-semibold text-[#74817C]">
                      {lang === "hi" ? "फोन नंबर स्रोत पर देखें" : "Phone not listed — check source"}
                    </span>
                  )}
                  <a
                    href={h.directions_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#174C43]/40 bg-white px-3 py-1.5 text-xs font-bold text-[#174C43] hover:bg-[#F7F8F6]"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    {t("emergency.directions")}
                  </a>
                  {h.source_url && (
                    <a
                      href={h.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#D4DCD7] bg-white px-3 py-1.5 text-xs font-semibold text-[#397C70] hover:underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Globe className="w-3.5 h-3.5" />
                      {lang === "hi" ? "वेबसाइट स्रोत" : "Source"}
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {(disclaimer || note) && (
        <div className="flex items-start gap-2.5 rounded-2xl bg-[#F4F6F4] border border-[#D7E0DA] px-4 py-3 text-sm text-[#202B29]">
          <ShieldCheck className="w-5 h-5 text-[#174C43] shrink-0 mt-0.5" />
          <div className="space-y-1">
            {disclaimer && <div className="font-semibold">{disclaimer}</div>}
            {note && <div className="text-xs text-[#52605B]">{note}</div>}
          </div>
        </div>
      )}
    </div>
  );
}
