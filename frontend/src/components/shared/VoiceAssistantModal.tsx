import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AlertTriangle,
  CalendarDays,
  CheckCircle2,
  ExternalLink,
  Globe,
  Mic,
  MicOff,
  Phone,
  RotateCcw,
  Send,
  Square,
  Users,
  Volume2,
  X,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import {
  isSpeechRecognitionSupported,
  listenOnce,
  speakText,
  stopSpeaking,
} from "@/lib/voice";
import { formatDateTime, formatTelHref, pickText } from "@/lib/utils";
import type { CareAssistantResponse } from "@/types";
import { StatusBadge } from "./StatusBadge";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  res?: CareAssistantResponse;
}

interface VoiceAssistantModalProps {
  open: boolean;
  onClose: () => void;
  onAction: (action: string, data?: Record<string, any>) => void;
  initialPrompt?: string;
}

export function VoiceAssistantModal({
  open,
  onClose,
  onAction,
  initialPrompt,
}: VoiceAssistantModalProps) {
  const { t, i18n } = useTranslation();
  const { user, updateVoiceRate, triggerRefresh } = useAuth();
  const lang = i18n.language === "hi" ? "hi" : "en";

  const [listening, setListening] = useState(false);
  const [interimText, setInterimText] = useState("");
  const [thinking, setThinking] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [manualInput, setManualInput] = useState("");
  const [error, setError] = useState("");
  const [lastFailedCommand, setLastFailedCommand] = useState<string | null>(null);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [location, setLocation] = useState("Nagpur");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [pendingConfirm, setPendingConfirm] = useState<{
    originalTranscript: string;
    pendingIntent: string;
    confirmLabel: string;
    cancelLabel: string;
    activityId?: number | null;
    data: Record<string, any>;
  } | null>(null);
  const [callBanner, setCallBanner] = useState<{
    name: string;
    phone: string;
    familyName?: string;
    familyPhone?: string;
  } | null>(null);
  const [rate, setRate] = useState(Number(user?.voice_rate || 0.9));

  const recRef = useRef<{ stop: () => void } | null>(null);
  const scrollEndRef = useRef<HTMLDivElement>(null);
  const initialPromptHandledRef = useRef<string | null>(null);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, pendingConfirm, callBanner, thinking]);

  useEffect(() => {
    if (!open) {
      recRef.current?.stop();
      stopSpeaking();
      setListening(false);
      setSpeaking(false);
      setInterimText("");
      initialPromptHandledRef.current = null;
      return;
    }
    if (turns.length === 0 && !historyLoaded) {
      setHistoryLoaded(true);
      apiRequest<any[]>("/api/voice/history?limit=6")
        .then((rows) => {
          const welcome: ChatTurn = {
            id: "welcome",
            role: "assistant",
            text:
              lang === "hi"
                ? "नमस्ते! मैं आपका केयर असिस्टेंट हूँ। नीचे बड़ा माइक बटन दबाएँ और हिंदी या अंग्रेज़ी में बोलें, या अपना सवाल लिखकर पूछें।"
                : "Hello! I am Care Assistant. Press the microphone button below to speak in English or Hindi, or type your message anytime.",
          };
          if (Array.isArray(rows) && rows.length > 0) {
            const pastTurns: ChatTurn[] = [];
            for (const row of [...rows].reverse()) {
              if (row.transcript) {
                pastTurns.push({
                  id: `hist-u-${row.id}`,
                  role: "user",
                  text: row.transcript,
                });
              }
              if (row.response_text) {
                pastTurns.push({
                  id: `hist-a-${row.id}`,
                  role: "assistant",
                  text: row.response_text,
                });
              }
            }
            setTurns([welcome, ...pastTurns]);
          } else {
            setTurns([welcome]);
          }
        })
        .catch(() => {
          setTurns([
            {
              id: "welcome",
              role: "assistant",
              text:
                lang === "hi"
                  ? "नमस्ते! मैं आपका केयर असिस्टेंट हूँ। नीचे बड़ा माइक बटन दबाएँ और हिंदी या अंग्रेज़ी में बोलें, या अपना सवाल लिखकर पूछें।"
                  : "Hello! I am Care Assistant. Press the microphone button below to speak in English or Hindi, or type your message anytime.",
            },
          ]);
        });
    }
    if (initialPrompt && initialPromptHandledRef.current !== initialPrompt) {
      initialPromptHandledRef.current = initialPrompt;
      submitCommand(initialPrompt);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialPrompt]);

  if (!open) return null;

  const speechSupported = isSpeechRecognitionSupported();

  const submitCommand = async (
    text: string,
    options?: { confirmed?: boolean; pendingIntent?: string; pendingPayload?: Record<string, any> }
  ) => {
    const clean = text.trim();
    if (!clean) {
      setError(
        lang === "hi"
          ? "कृपया पहले कोई संदेश लिखें या माइक दबाकर बोलें।"
          : "Please type a message or press the microphone to speak first."
      );
      return;
    }
    setError("");
    setLastFailedCommand(null);
    setInterimText("");
    setCallBanner(null);

    if (!options?.confirmed) {
      setTurns((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", text: clean }]);
    } else {
      setTurns((prev) => [
        ...prev,
        {
          id: `u-c-${Date.now()}`,
          role: "user",
          text: lang === "hi" ? "हाँ, पुष्टि करता हूँ" : "Yes, confirmed",
        },
      ]);
    }

    setThinking(true);
    try {
      const res = await apiRequest<CareAssistantResponse>("/api/voice/command", {
        method: "POST",
        body: JSON.stringify({
          transcript: clean,
          language: lang,
          confirmed: Boolean(options?.confirmed),
          pending_intent: options?.pendingIntent || null,
          pending_payload: options?.pendingPayload || null,
          location,
        }),
      });

      setTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: res.spoken_text,
          res,
        },
      ]);

      setSpeaking(true);
      speakText(res.spoken_text, res.language || lang, rate, () => setSpeaking(false));

      if (res.requires_confirmation) {
        setPendingConfirm({
          originalTranscript: clean,
          pendingIntent: (res.data?.pending_intent as string) || res.intent,
          confirmLabel:
            res.confirm_label || (lang === "hi" ? "हाँ, आगे बढ़ें" : "YES, PROCEED"),
          cancelLabel: res.cancel_label || (lang === "hi" ? "रद्द करें" : "CANCEL"),
          activityId: res.activity_id,
          data: res.data || {},
        });
      } else {
        setPendingConfirm(null);
        if (res.action === "initiate_call" && res.data?.phone) {
          setCallBanner({
            name: res.data.name || res.data.phone,
            phone: res.data.phone,
            familyName: res.data.family_contact_name,
            familyPhone: res.data.family_contact_phone,
          });
          // Opens device calling screen — never claims call was answered!
          window.location.href = formatTelHref(res.data.phone);
          triggerRefresh();
        } else if (res.action === "refresh_data" || res.response_type === "appointment_booked") {
          triggerRefresh();
        } else if (res.action === "open_emergency_modal") {
          onAction("open_emergency_modal", res.data);
        } else if (
          res.action === "scroll_tasks" ||
          res.action === "scroll_otp_section" ||
          res.action === "scroll_checkin"
        ) {
          // Keep assistant open so user sees structured result + hears speech!
        }
      }
    } catch (e: any) {
      setLastFailedCommand(clean);
      setError(
        e.message ||
          (lang === "hi"
            ? "केयर असिस्टेंट से संपर्क नहीं हो सका। कृपया दोबारा प्रयास करें।"
            : "Could not reach Care Assistant right now. Please tap Retry.")
      );
    } finally {
      setThinking(false);
    }
  };

  const toggleListen = () => {
    if (listening) {
      recRef.current?.stop();
      setListening(false);
      return;
    }
    stopSpeaking();
    setError("");
    setInterimText("");
    setListening(true);
    recRef.current = listenOnce(lang, {
      onInterim: (tText) => setInterimText(tText),
      onResult: (finalText) => {
        setListening(false);
        setInterimText("");
        submitCommand(finalText);
      },
      onError: (msg) => {
        setListening(false);
        setInterimText("");
        setError(msg);
      },
      onEnd: () => setListening(false),
    });
  };

  const examples =
    lang === "hi"
      ? [
          "मुझे एम्बुलेंस बुलानी है।",
          "मेरी बेटी को फोन लगाओ।",
          "आज मुझे क्या करना है?",
          "मेरा चेक-इन कर दो।",
          "मुझे नजदीकी अस्पताल दिखाओ।",
          "मेरे डॉक्टर की अपॉइंटमेंट कब है?",
        ]
      : [
          "What tasks do I have today?",
          "Has Amit completed today's visit?",
          "Call my daughter",
          "Find a nearby hospital",
          "I want to check in",
          "Book a doctor appointment tomorrow at 11:15",
          "Call an ambulance",
        ];

  const isEmergencyConfirm =
    pendingConfirm &&
    (pendingConfirm.pendingIntent === "CALL_AMBULANCE" ||
      pendingConfirm.pendingIntent === "REQUEST_HELP");

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4">
      <div className="w-full max-w-2xl max-h-[94vh] flex flex-col rounded-3xl bg-white border-2 border-[#D7E0DA] shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between bg-[#174C43] px-5 sm:px-6 py-4 text-white shrink-0">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15">
              <Volume2 className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-xl font-extrabold">{t("voice.title")}</h2>
              <p className="text-xs text-emerald-100">{t("voice.subtitle")}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label={lang === "hi" ? "शहर चुनें" : "Select care city"}
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="hidden sm:block rounded-xl bg-white/15 border border-white/25 px-2.5 py-1.5 text-xs font-bold text-white"
            >
              <option value="Nagpur" className="text-[#202B29]">Nagpur</option>
              <option value="Mumbai" className="text-[#202B29]">Mumbai</option>
              <option value="Pune" className="text-[#202B29]">Pune</option>
              <option value="Delhi" className="text-[#202B29]">Delhi</option>
              <option value="Wardha" className="text-[#202B29]">Wardha</option>
            </select>
            <button
              type="button"
              onClick={() => {
                recRef.current?.stop();
                stopSpeaking();
                onClose();
              }}
              className="rounded-xl p-2 hover:bg-white/15"
              aria-label={t("common.close")}
            >
              <X className="w-6 h-6" />
            </button>
          </div>
        </div>

        {/* Conversation Area */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4 bg-[#F7F8F6]">
          {!speechSupported && (
            <div className="rounded-2xl bg-[#FFFAEB] border border-[#FEDF89] px-4 py-3 text-sm text-[#7A3205]">
              {lang === "hi"
                ? "इस ब्राउज़र में माइक द्वारा लिखना उपलब्ध नहीं है — कृपया नीचे टाइप करें या सुझाव बटन दबाएँ।"
                : "Voice typing is not supported in this browser. Please type your request below or tap a quick button."}
            </div>
          )}

          {turns.map((turn) => (
            <div
              key={turn.id}
              className={`flex flex-col ${turn.role === "user" ? "items-end" : "items-start"} gap-2`}
            >
              <div
                className={`max-w-[92%] rounded-2xl px-4 py-3 text-base leading-relaxed border ${
                  turn.role === "user"
                    ? "bg-[#174C43] text-white border-[#174C43]"
                    : "bg-white text-[#202B29] border-[#D7E0DA]"
                }`}
              >
                {turn.text}
                {turn.role === "assistant" && turn.res && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setSpeaking(true);
                        speakText(turn.text, turn.res?.language || lang, rate, () =>
                          setSpeaking(false)
                        );
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#E8F0EB] px-2.5 py-1 text-xs font-bold text-[#174C43]"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      {t("voice.repeat")}
                    </button>
                    {speaking && (
                      <button
                        type="button"
                        onClick={() => {
                          stopSpeaking();
                          setSpeaking(false);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#B42318] px-2.5 py-1 text-xs font-bold text-white"
                      >
                        <Square className="w-3 h-3" />
                        {t("voice.stopSpeaking")}
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Structured Task Status Cards */}
              {turn.res?.response_type === "tasks" && Array.isArray(turn.res.data?.tasks) && turn.res.data.tasks.length > 0 && (
                <div className="w-full max-w-[96%] space-y-2">
                  {turn.res.data.tasks.map((tk: any) => (
                    <div
                      key={tk.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white border border-[#D7E0DA] px-4 py-3"
                    >
                      <div>
                        <div className="font-bold text-base text-[#202B29]">
                          {pickText(tk.title, tk.title_hi, lang)}
                        </div>
                        <div className="text-xs text-[#52605B]">{tk.assigned_to_name}</div>
                      </div>
                      <StatusBadge status={tk.status} className="text-xs px-3 py-1" />
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={() => onAction("navigate_tasks")}
                    className="rounded-xl border border-[#174C43] bg-[#E8F0EB] px-4 py-2 text-sm font-bold text-[#174C43]"
                  >
                    {lang === "hi" ? "सभी कार्य देखें" : "Open My Tasks"}
                  </button>
                </div>
              )}

              {/* Structured Appointment Conflict / Free Slots Cards */}
              {(turn.res?.response_type === "appointment_conflict" ||
                turn.res?.response_type === "appointment_availability") && (
                <div className="w-full max-w-[96%] rounded-2xl border-2 border-[#FEDF89] bg-[#FFFAEB] p-4 space-y-3">
                  <div className="flex items-center gap-2 font-bold text-sm text-[#7A3205]">
                    <CalendarDays className="w-4 h-4" />
                    {turn.res.response_type === "appointment_conflict"
                      ? lang === "hi"
                        ? "उस समय डॉक्टर व्यस्त हैं — खाली समय चुनें:"
                        : "Doctor is busy at that time — tap a free slot:"
                      : lang === "hi"
                      ? "उपलब्ध खाली समय:"
                      : "Available free slots:"}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {(turn.res.data?.next_available_slots || turn.res.data?.available_times || []).map(
                      (slot: string) => (
                        <button
                          key={slot}
                          type="button"
                          onClick={() =>
                            submitCommand(
                              lang === "hi"
                                ? `${turn.res?.data?.date} को ${slot} बजे डॉक्टर अपॉइंटमेंट बुक करें`
                                : `Book a doctor appointment on ${turn.res?.data?.date} at ${slot}`
                            )
                          }
                          className="rounded-xl bg-white border-2 border-[#174C43] px-4 py-2 text-base font-bold text-[#174C43] hover:bg-[#E8F0EB]"
                        >
                          {slot}
                        </button>
                      )
                    )}
                  </div>
                </div>
              )}

              {/* Structured Hospital Cards */}
              {turn.res?.response_type === "hospitals" && Array.isArray(turn.res.data?.hospitals) && turn.res.data.hospitals.length > 0 && (
                <div className="w-full max-w-[96%] space-y-2.5">
                  {turn.res.retrieved_at && (
                    <div className="text-xs text-[#52605B]">
                      {lang === "hi" ? "जानकारी ली गई" : "Retrieved"}:{" "}
                      {formatDateTime(turn.res.retrieved_at, lang)}
                    </div>
                  )}
                  {turn.res.data.hospitals.slice(0, 4).map((h: any) => (
                    <div
                      key={h.id}
                      className="rounded-2xl bg-white border border-[#D7E0DA] p-4 space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="font-bold text-base text-[#202B29]">
                          {pickText(h.name, h.name_hi, lang)}
                        </div>
                        {h.is_official && (
                          <span className="rounded-full bg-[#E8F0EB] px-2 py-0.5 text-[11px] font-bold text-[#174C43]">
                            {lang === "hi" ? "आधिकारिक" : "Official"}
                          </span>
                        )}
                      </div>
                      <div className="text-sm text-[#52605B]">{h.address}</div>
                      <div className="flex flex-wrap gap-2">
                        {h.phone && (
                          <a
                            href={formatTelHref(h.phone)}
                            className="inline-flex items-center gap-1 rounded-xl bg-[#174C43] px-3 py-1.5 text-xs font-bold text-white"
                          >
                            <Phone className="w-3.5 h-3.5" /> {h.phone}
                          </a>
                        )}
                        <a
                          href={h.directions_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-xl border border-[#174C43]/40 bg-[#E8F0EB] px-3 py-1.5 text-xs font-bold text-[#174C43]"
                        >
                          <ExternalLink className="w-3.5 h-3.5" /> {t("emergency.directions")}
                        </a>
                        {h.source_url && (
                          <a
                            href={h.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-xl border border-[#D4DCD7] px-3 py-1.5 text-xs font-semibold text-[#397C70]"
                          >
                            <Globe className="w-3.5 h-3.5" /> {lang === "hi" ? "स्रोत" : "Source"}
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                  {turn.res.disclaimer && (
                    <div className="rounded-xl bg-[#FFFAEB] border border-[#FEDF89] px-3.5 py-2 text-xs text-[#7A3205]">
                      {turn.res.disclaimer}
                    </div>
                  )}
                </div>
              )}

              {/* Source links for Guidelines / Care Services / Doctor Discovery / Live AI Answers */}
              {(turn.res?.response_type === "guidelines" ||
                turn.res?.response_type === "care_services" ||
                turn.res?.response_type === "doctor_discovery" ||
                turn.res?.response_type === "ai_answer") &&
                ((Array.isArray(turn.res.sources) && turn.res.sources.length > 0) ||
                  turn.res.disclaimer) && (
                  <div className="w-full max-w-[96%] rounded-2xl bg-white border border-[#D7E0DA] p-4 space-y-2">
                    {turn.res.data?.answer && (
                      <p className="text-sm text-[#202B29]">{turn.res.data.answer}</p>
                    )}
                    {Array.isArray(turn.res.sources) && turn.res.sources.length > 0 && (
                      <>
                        <div className="text-xs font-bold text-[#174C43]">
                          {lang === "hi" ? "स्रोत लिंक:" : "Sources:"}{" "}
                          {turn.res.retrieved_at && (
                            <span className="font-normal text-[#52605B]">
                              ({formatDateTime(turn.res.retrieved_at, lang)})
                            </span>
                          )}
                        </div>
                        <ul className="space-y-1.5">
                          {turn.res.sources.slice(0, 5).map((src, i) => (
                            <li key={`${src.url}-${i}`}>
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#397C70] hover:underline break-all"
                              >
                                <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                                <span>{src.title || src.url}</span>
                                {src.is_official && (
                                  <span className="rounded bg-[#E8F0EB] px-1.5 py-0.5 text-[10px] text-[#174C43] shrink-0">
                                    {lang === "hi" ? "आधिकारिक" : "Official"}
                                  </span>
                                )}
                              </a>
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                    {turn.res.disclaimer && (
                      <div className="rounded-xl bg-[#FFFAEB] border border-[#FEDF89] px-3 py-2 text-xs text-[#7A3205]">
                        {turn.res.disclaimer}
                      </div>
                    )}
                  </div>
                )}

              {turn.res?.response_type === "ai_unavailable" && turn.res.data?.retry_allowed && (
                <button
                  type="button"
                  onClick={() => {
                    const prevUser = [...turns].reverse().find((x) => x.role === "user");
                    if (prevUser) submitCommand(prevUser.text);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border-2 border-[#174C43] bg-white px-4 py-2 text-sm font-bold text-[#174C43] hover:bg-[#E8F0EB]"
                >
                  <RotateCcw className="w-4 h-4" />
                  {lang === "hi" ? "दोबारा प्रयास करें" : "Retry"}
                </button>
              )}

              {turn.res?.response_type === "otp_info" && (
                <button
                  type="button"
                  onClick={() => onAction("scroll_otp_section")}
                  className="rounded-xl bg-[#174C43] px-4 py-2 text-sm font-bold text-white"
                >
                  {lang === "hi" ? "मेरा ओटीपी इनबॉक्स देखें" : "Open My OTP Inbox"}
                </button>
              )}

              {turn.res?.response_type === "checkin_completed" && (
                <div className="inline-flex items-center gap-2 rounded-xl bg-[#E6F4EA] border border-[#B7DFC2] px-4 py-2 text-sm font-bold text-[#135A35]">
                  <CheckCircle2 className="w-4 h-4" />
                  {lang === "hi" ? "चेक-इन पूरा हुआ" : "Check-in Recorded"}
                </div>
              )}
            </div>
          ))}

          {/* Confirmation Card */}
          {pendingConfirm && (
            <div
              className={`rounded-3xl border-2 p-5 text-center space-y-4 ${
                isEmergencyConfirm
                  ? "border-[#B42318] bg-[#FEF3F2]"
                  : "border-[#174C43] bg-[#E8F0EB]"
              }`}
            >
              {isEmergencyConfirm && (
                <div className="flex items-center justify-center gap-2 text-[#B42318] font-extrabold text-xl">
                  <AlertTriangle className="w-6 h-6" />
                  {pendingConfirm.data?.phone || "108"}
                </div>
              )}
              <div className="flex flex-col sm:flex-row justify-center gap-3">
                <button
                  type="button"
                  onClick={() =>
                    submitCommand(pendingConfirm.originalTranscript, {
                      confirmed: true,
                      pendingIntent: pendingConfirm.pendingIntent,
                      pendingPayload: pendingConfirm.data,
                    })
                  }
                  className={`rounded-2xl px-7 py-4 text-lg font-extrabold text-white ${
                    isEmergencyConfirm
                      ? "bg-[#B42318] hover:bg-[#912018]"
                      : "bg-[#174C43] hover:bg-[#103730]"
                  }`}
                >
                  {pendingConfirm.confirmLabel}
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    const cancelledId = pendingConfirm?.activityId;
                    setPendingConfirm(null);
                    if (cancelledId) {
                      try {
                        await apiRequest(`/api/voice/cancel/${cancelledId}`, { method: "POST" });
                        triggerRefresh();
                      } catch {
                        // ignore transient logging failure
                      }
                    }
                    setTurns((prev) => [
                      ...prev,
                      {
                        id: `cancel-${Date.now()}`,
                        role: "assistant",
                        text:
                          lang === "hi"
                            ? "ठीक है, मैंने रद्द कर दिया।"
                            : "Okay, cancelled. No action was taken.",
                      },
                    ]);
                  }}
                  className="rounded-2xl border-2 border-[#202B29]/25 bg-white px-7 py-4 text-lg font-bold text-[#202B29]"
                >
                  {pendingConfirm.cancelLabel}
                </button>
              </div>
            </div>
          )}

          {/* Post-dial honest status banner */}
          {callBanner && (
            <div className="rounded-2xl border-2 border-[#174C43] bg-white p-4 space-y-3">
              <div className="text-lg font-extrabold text-[#174C43]">
                {lang === "hi"
                  ? `फोन स्क्रीन खोली गई: ${callBanner.phone}`
                  : `Calling interface opened: ${callBanner.phone}`}
              </div>
              <p className="text-sm text-[#52605B]">
                {lang === "hi"
                  ? "महत्वपूर्ण: कॉल स्क्रीन खुलने का मतलब यह नहीं है कि कॉल जुड़ गई है। कृपया अपने फोन पर कॉल पूरा करें।"
                  : "Important: Opening the calling interface does NOT confirm that the call has been completed or answered."}
              </p>
              <div className="flex flex-wrap gap-2.5">
                <a
                  href={formatTelHref(callBanner.phone)}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#B42318] px-4 py-2.5 text-sm font-extrabold text-white"
                >
                  <Phone className="w-4 h-4" />
                  {callBanner.phone}
                </a>
                {callBanner.phone === "108" && callBanner.familyPhone && (
                  <button
                    type="button"
                    onClick={() =>
                      submitCommand(lang === "hi" ? "मेरी बेटी को फोन लगाओ" : "Call my daughter")
                    }
                    className="inline-flex items-center gap-2 rounded-xl border-2 border-[#174C43] bg-[#E8F0EB] px-4 py-2.5 text-sm font-bold text-[#174C43]"
                  >
                    <Users className="w-4 h-4" />
                    {lang === "hi" ? "परिवार को भी कॉल करें" : "Contact Family"}
                  </button>
                )}
              </div>
            </div>
          )}

          {thinking && (
            <div className="inline-flex items-center gap-2.5 rounded-2xl bg-white border border-[#D7E0DA] px-4 py-3 text-sm font-semibold text-[#174C43]">
              <span className="h-3.5 w-3.5 rounded-full border-2 border-[#174C43] border-t-transparent animate-spin" />
              {t("voice.thinking")}
            </div>
          )}
          {error && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#FEF3F2] border border-[#FECDCA] px-4 py-2.5 text-sm font-medium text-[#B42318]">
              <span>{error}</span>
              {lastFailedCommand && (
                <button
                  type="button"
                  onClick={() => submitCommand(lastFailedCommand)}
                  className="inline-flex items-center gap-1 rounded-lg bg-white border border-[#FECDCA] px-3 py-1 text-xs font-bold text-[#B42318] hover:bg-[#FEE4E2]"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  {lang === "hi" ? "दोबारा प्रयास करें" : "Retry"}
                </button>
              )}
            </div>
          )}
          <div ref={scrollEndRef} />
        </div>

        {/* Bottom Controls: Big Mic + Listening Indicator + Text Fallback */}
        <div className="bg-white border-t-2 border-[#D7E0DA] p-4 sm:p-5 space-y-3 shrink-0">
          <div className="flex items-center justify-center gap-4">
            <button
              type="button"
              onClick={toggleListen}
              className={`flex h-20 w-20 shrink-0 items-center justify-center rounded-full border-4 transition-colors ${
                listening
                  ? "bg-[#B42318] border-[#FECDCA] text-white"
                  : "bg-[#174C43] border-[#E8F0EB] text-white hover:bg-[#103730]"
              }`}
              aria-label={listening ? t("voice.listening") : t("voice.tapToSpeak")}
            >
              {listening ? <MicOff className="w-9 h-9" /> : <Mic className="w-9 h-9" />}
            </button>
            <div className="text-left">
              <div className={`text-lg font-extrabold ${listening ? "text-[#B42318]" : "text-[#174C43]"}`}>
                {listening
                  ? t("voice.listening")
                  : thinking
                  ? t("voice.thinking")
                  : t("voice.tapToSpeak")}
              </div>
              {interimText ? (
                <div className="text-sm text-[#202B29]">“{interimText}”</div>
              ) : (
                <div className="text-xs text-[#52605B]">
                  {lang === "hi"
                    ? "केवल बटन दबाने पर ही सुनता है — लगातार रिकॉर्डिंग नहीं होती।"
                    : "Listens only when you press the microphone. Never records continuously."}
                </div>
              )}
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!manualInput.trim()) {
                setError(
                  lang === "hi"
                    ? "कृपया पहले कोई संदेश लिखें।"
                    : "Please enter a message before sending."
                );
                return;
              }
              submitCommand(manualInput);
              setManualInput("");
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={manualInput}
              disabled={thinking}
              onChange={(e) => {
                setManualInput(e.target.value);
                if (error) setError("");
              }}
              placeholder={t("voice.fallbackPlaceholder")}
              className="flex-1 rounded-2xl border-2 border-[#D4DCD7] px-4 py-3 text-base focus:border-[#174C43] disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={thinking}
              className="inline-flex items-center gap-1.5 rounded-2xl bg-[#174C43] px-5 py-3 text-base font-bold text-white hover:bg-[#103730] disabled:opacity-60"
            >
              <Send className="w-5 h-5" />
              {t("voice.send")}
            </button>
          </form>

          <div className="flex flex-wrap gap-1.5">
            {examples.slice(0, 4).map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => submitCommand(ex)}
                className="rounded-full border border-[#D4DCD7] bg-[#F7F8F6] px-3 py-1.5 text-xs font-semibold text-[#202B29] hover:bg-[#E8F0EB] hover:border-[#174C43]"
              >
                {ex}
              </button>
            ))}
          </div>

          <div className="flex items-center justify-between text-xs text-[#52605B]">
            <label>
              {t("voice.speed")}: {rate.toFixed(2)}x
            </label>
            <input
              type="range"
              min="0.7"
              max="1.2"
              step="0.05"
              value={rate}
              onChange={(e) => {
                setRate(Number(e.target.value));
                updateVoiceRate(e.target.value);
              }}
              className="w-36 accent-[#174C43]"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
