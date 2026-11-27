import React from "react";
import { User, Users, Plus, Calendar, ShieldCheck, ChevronRight, FileText, Activity } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { FamilyMember } from "../services/api";

interface FamilyHubScreenProps {
  currentLang: string;
  audioMode: boolean;
  members: FamilyMember[];
  onSelectMember: (member: FamilyMember) => void;
  onAddNewMember: () => void;
  onOpenRights: () => void;
  onOpenQueue: () => void;
}

export const FamilyHubScreen: React.FC<FamilyHubScreenProps> = ({
  currentLang,
  audioMode,
  members,
  onSelectMember,
  onAddNewMember,
  onOpenRights,
  onOpenQueue,
}) => {
  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const audioPrompt = t("audio.select_patient", "Select which family member this hospital visit is for, or add a new person.");

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-5">
      {/* Voice Prompt Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      {/* Header & Quick Action */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-ayur-dark flex items-center gap-2">
            <Users className="w-5 h-5 text-ayur-primary" />
            <span>{t("family.title", "Family Profiles")}</span>
          </h2>
          <p className="text-xs text-ayur-muted mt-0.5">
            {t("family.subtitle", "Choose a patient to pre-book a consultation or view passes")}
          </p>
        </div>

        <button
          type="button"
          onClick={onAddNewMember}
          className="inline-flex items-center gap-1.5 px-3 py-2 bg-ayur-primary text-white rounded-xl text-xs font-semibold hover:bg-ayur-dark active:scale-95 transition-all shadow-sm"
        >
          <Plus className="w-4 h-4" />
          <span>{t("family.add_member", "Add Person")}</span>
        </button>
      </div>

      {/* Family Members Grid / Cards */}
      <div className="space-y-3">
        {members.length === 0 ? (
          <div className="bg-white rounded-2xl p-8 border border-dashed border-ayur-border text-center space-y-3">
            <div className="w-12 h-12 bg-ayur-raised rounded-2xl flex items-center justify-center mx-auto text-ayur-muted">
              <User className="w-6 h-6" />
            </div>
            <div>
              <p className="font-semibold text-sm text-ayur-dark">
                {t("family.no_members", "No family members registered yet")}
              </p>
              <p className="text-xs text-ayur-muted mt-1">
                {t("family.add_first_prompt", "Add yourself or a family member to generate an intake pass")}
              </p>
            </div>
            <button
              type="button"
              onClick={onAddNewMember}
              className="py-2.5 px-5 bg-ayur-primary text-white rounded-xl text-xs font-bold hover:bg-ayur-dark active:scale-95 transition-all"
            >
              {t("family.register_now", "Register Patient")}
            </button>
          </div>
        ) : (
          members.map((member) => (
            <div
              key={member.id}
              onClick={() => onSelectMember(member)}
              className="bg-white rounded-2xl p-4 sm:p-5 border border-ayur-border hover:border-ayur-primary hover:shadow-md cursor-pointer transition-all flex items-center justify-between group"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <div className="w-11 h-11 rounded-2xl bg-ayur-raised group-hover:bg-ayur-primary/10 flex items-center justify-center text-ayur-primary flex-shrink-0 transition-colors">
                  <User className="w-5 h-5" />
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h3 className="font-bold text-sm sm:text-base text-ayur-dark truncate">
                      {member.name}
                    </h3>
                    {member.native_name && member.native_name !== member.name && (
                      <span className="text-xs font-normal text-ayur-muted px-1.5 py-0.5 bg-ayur-raised rounded">
                        {member.native_name}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-ayur-muted mt-0.5 flex-wrap">
                    <span className="capitalize font-medium text-ayur-primary">
                      {member.relationship}
                    </span>
                    <span>•</span>
                    <span>{member.age} yrs</span>
                    <span>•</span>
                    <span className="capitalize">{member.gender}</span>
                    {member.uhid && (
                      <>
                        <span>•</span>
                        <span className="font-mono text-emerald-700 bg-emerald-50 px-1.5 py-0.2 rounded font-semibold">
                          {member.uhid}
                        </span>
                      </>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 flex-shrink-0 ml-2">
                <span className="hidden sm:inline-flex items-center gap-1 text-xs font-semibold text-ayur-primary bg-ayur-primary/5 px-2.5 py-1 rounded-lg">
                  <Calendar className="w-3.5 h-3.5" />
                  <span>Book Visit</span>
                </span>
                <ChevronRight className="w-5 h-5 text-ayur-muted group-hover:text-ayur-primary group-hover:translate-x-0.5 transition-all" />
              </div>
            </div>
          ))
        )}
      </div>

      {/* Auxiliary Nav Buttons (Queue, DPDP Rights) */}
      <div className="grid grid-cols-2 gap-3 pt-2">
        <button
          type="button"
          onClick={onOpenQueue}
          className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3"
        >
          <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center flex-shrink-0">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-ayur-dark">Live Queue</div>
            <div className="text-[11px] text-ayur-muted">Check token status</div>
          </div>
        </button>

        <button
          type="button"
          onClick={onOpenRights}
          className="p-3.5 bg-white rounded-2xl border border-ayur-border hover:border-ayur-primary hover:shadow-sm text-left transition-all flex items-center gap-3"
        >
          <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center flex-shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-ayur-dark">Privacy & Rights</div>
            <div className="text-[11px] text-ayur-muted">DPDP 2023 requests</div>
          </div>
        </button>
      </div>
    </div>
  );
};
