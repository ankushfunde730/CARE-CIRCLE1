/**
 * Modular Web Speech API Voice Assistant Service.
 * Supports Hindi (hi-IN) and English (en-IN) speech recognition & synthesis
 * with graceful fallback when the browser does not support Web Speech API.
 * Strictly consent-based — never listens continuously in the background.
 */

type SpeechRecognitionCtor = new () => {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  continuous: boolean;
  onresult: ((ev: any) => void) | null;
  onerror: ((ev: any) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

function getRecognitionCtor(): SpeechRecognitionCtor | null {
  const w = window as any;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported(): boolean {
  return Boolean(getRecognitionCtor());
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function listenOnce(
  language: "en" | "hi",
  callbacks: {
    onInterim?: (transcript: string) => void;
    onResult: (transcript: string) => void;
    onError: (errMsg: string) => void;
    onEnd: () => void;
  }
): { stop: () => void } | null {
  const Ctor = getRecognitionCtor();
  if (!Ctor) {
    callbacks.onError(
      language === "hi"
        ? "यह ब्राउज़र वॉइस इनपुट सपोर्ट नहीं करता। कृपया नीचे लिखकर पूछें।"
        : "Speech recognition is not supported in this browser. Please type your request below."
    );
    return null;
  }

  const recognition = new Ctor();
  recognition.lang = language === "hi" ? "hi-IN" : "en-IN";
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  recognition.continuous = false; // Consent-based single utterance — never records continuously!

  let finalHandled = false;

  recognition.onresult = (event: any) => {
    let interimText = "";
    let finalText = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const chunk = event.results[i][0]?.transcript || "";
      if (event.results[i].isFinal) {
        finalText += chunk;
      } else {
        interimText += chunk;
      }
    }
    if (interimText.trim()) {
      callbacks.onInterim?.(interimText.trim());
    }
    if (finalText.trim() && !finalHandled) {
      finalHandled = true;
      callbacks.onResult(finalText.trim());
    }
  };
  recognition.onerror = (event: any) => {
    if (event.error === "no-speech") {
      callbacks.onError(
        language === "hi"
          ? "कोई आवाज़ सुनाई नहीं दी। कृपया फिर से बटन दबाकर बोलें।"
          : "No speech detected. Please press the microphone and try again."
      );
      return;
    }
    callbacks.onError(
      event.error === "not-allowed"
        ? language === "hi"
          ? "माइक्रोफ़ोन की अनुमति नहीं मिली। कृपया ब्राउज़र सेटिंग में अनुमति दें या नीचे लिखें।"
          : "Microphone permission was denied. Please allow access or type your message below."
        : language === "hi"
        ? `आवाज़ पहचानने में समस्या (${event.error})। कृपया लिखकर पूछें।`
        : `Voice error (${event.error}). You can type your message below.`
    );
  };
  recognition.onend = () => callbacks.onEnd();

  try {
    recognition.start();
  } catch {
    callbacks.onError(
      language === "hi"
        ? "माइक्रोफ़ोन शुरू नहीं हो पाया। कृपया दोबारा प्रयास करें।"
        : "Could not start microphone. Please try again."
    );
    callbacks.onEnd();
    return null;
  }

  return {
    stop: () => {
      try {
        recognition.stop();
      } catch {
        // ignore
      }
    },
  };
}

export function speakText(
  text: string,
  language: "en" | "hi",
  rate: number = 0.92,
  onEnd?: () => void
) {
  if (!isSpeechSynthesisSupported()) {
    onEnd?.();
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = language === "hi" ? "hi-IN" : "en-IN";
  utterance.rate = Math.min(1.4, Math.max(0.65, rate));

  const voices = window.speechSynthesis.getVoices();
  const targetPrefix = language === "hi" ? "hi" : "en-IN";
  const matched =
    voices.find((v) => v.lang.toLowerCase().startsWith(targetPrefix.toLowerCase())) ||
    voices.find((v) => v.lang.toLowerCase().startsWith(language));
  if (matched) utterance.voice = matched;

  utterance.onend = () => onEnd?.();
  utterance.onerror = () => onEnd?.();
  window.speechSynthesis.speak(utterance);
}

export function stopSpeaking() {
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}
