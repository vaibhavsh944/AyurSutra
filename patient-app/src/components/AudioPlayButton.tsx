import React from "react";
import { Volume2 } from "lucide-react";
import { audioService } from "../services/audio";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";

interface AudioPlayButtonProps {
  textToSpeak: string;
  lang: string;
  className?: string;
  compact?: boolean;
}

export const AudioPlayButton: React.FC<AudioPlayButtonProps> = ({
  textToSpeak,
  lang,
  className = "",
  compact = false,
}) => {
  const label =
    SHARED_TRANSLATIONS["common.play_audio"]?.[lang] ||
    SHARED_TRANSLATIONS["common.play_audio"]?.["en"] ||
    "Play Voice Guidance";

  const handlePlay = (e: React.MouseEvent) => {
    e.stopPropagation();
    audioService.speak(textToSpeak, lang);
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={handlePlay}
        aria-label={label}
        title={label}
        className={`p-2 rounded-full text-ayur-primary hover:bg-ayur-raised/50 active:scale-95 transition-all ${className}`}
      >
        <Volume2 className="w-5 h-5" />
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={handlePlay}
      className={`inline-flex items-center gap-2 px-3 py-1.5 text-xs font-medium rounded-lg bg-ayur-raised text-ayur-dark hover:bg-ayur-secondary/30 active:scale-95 transition-all ${className}`}
    >
      <Volume2 className="w-4 h-4 text-ayur-primary" />
      <span>{label}</span>
    </button>
  );
};
