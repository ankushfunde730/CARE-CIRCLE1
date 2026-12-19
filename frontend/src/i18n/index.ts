import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import hi from "./hi.json";

const savedLang = localStorage.getItem("care_circle_lang") || "en";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    hi: { translation: hi },
  },
  lng: savedLang === "hi" ? "hi" : "en",
  fallbackLng: "en",
  interpolation: {
    escapeValue: false,
  },
});

export function setAppLanguage(lang: "en" | "hi") {
  localStorage.setItem("care_circle_lang", lang);
  i18n.changeLanguage(lang);
  document.documentElement.lang = lang;
}

export default i18n;
