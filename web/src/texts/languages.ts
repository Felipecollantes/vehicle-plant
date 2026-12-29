import i18next from "i18next";
import { initReactI18next } from "react-i18next";
import { en } from "./en";
import { es } from "./es";

declare module "i18next" {
  interface CustomTypeOptions {
    resources: { translation: typeof es };
  }
}

// Each language says its own name, whatever the language of the page.
export const LANGUAGES = [
  { code: "es", name: "Español" },
  { code: "en", name: "English" },
] as const;
type Language = (typeof LANGUAGES)[number]["code"];

const SAVED = "language";

function readSaved(): string | null {
  try {
    return localStorage.getItem(SAVED);
  } catch {
    // The browser can forbid keeping data: then each visit starts in Spanish.
    return null;
  }
}

function save(language: Language): void {
  try {
    localStorage.setItem(SAVED, language);
  } catch {
    // Forbidden: the language changes all the same, but it is not remembered.
  }
}

export async function startLanguages(): Promise<void> {
  i18next.on("languageChanged", (language) => {
    document.documentElement.lang = language;
  });
  await i18next.use(initReactI18next).init({
    resources: { es: { translation: es }, en: { translation: en } },
    lng: readSaved() ?? "es",
    supportedLngs: LANGUAGES.map(({ code }) => code),
    fallbackLng: "es",
    // React already writes any text safely.
    interpolation: { escapeValue: false },
  });
}

export async function changeLanguage(language: Language): Promise<void> {
  save(language);
  await i18next.changeLanguage(language);
}
