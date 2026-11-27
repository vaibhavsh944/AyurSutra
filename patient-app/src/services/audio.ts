/**
 * AyurSutra Audio Guidance Service.
 * Implements PRD Section 8.2:
 * - "Use pictures and spoken instructions" toggle.
 * - Spoken sentences strictly under 15 words.
 * - Accessible speech feedback for all consent clauses and major actions.
 */

const LANG_VOICE_MAP: Record<string, string> = {
  en: "en-IN",
  kn: "kn-IN",
  hi: "hi-IN",
  mr: "mr-IN",
};

export class AudioService {
  private isEnabled: boolean = false;
  private currentUtterance: SpeechSynthesisUtterance | null = null;

  constructor() {
    this.isEnabled = localStorage.getItem("ayursutra_audio_mode") === "true";
  }

  isAudioMode(): boolean {
    return this.isEnabled;
  }

  setAudioMode(enabled: boolean) {
    this.isEnabled = enabled;
    localStorage.setItem("ayursutra_audio_mode", enabled ? "true" : "false");
    if (!enabled) {
      this.stop();
    }
  }

  speak(text: string, lang: string = "en") {
    if (!("speechSynthesis" in window)) {
      console.warn("SpeechSynthesis not supported on this browser/device.");
      return;
    }

    this.stop();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = LANG_VOICE_MAP[lang] || "en-IN";
    utterance.rate = 0.95; // Slightly slower for clarity
    utterance.pitch = 1.0;

    // Pick a matching Indian regional voice if available
    const voices = window.speechSynthesis.getVoices();
    const matchingVoice = voices.find(
      (v) => v.lang.toLowerCase().startsWith(utterance.lang.toLowerCase()) || v.lang.includes("IN")
    );
    if (matchingVoice) {
      utterance.voice = matchingVoice;
    }

    this.currentUtterance = utterance;
    window.speechSynthesis.speak(utterance);
  }

  stop() {
    if ("speechSynthesis" in window && window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
    }
    this.currentUtterance = null;
  }
}

export const audioService = new AudioService();
