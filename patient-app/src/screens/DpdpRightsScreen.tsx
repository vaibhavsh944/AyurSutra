import React, { useState, useEffect } from "react";
import { ShieldAlert, FileText, UserX, UserPlus, MessageSquare, ArrowLeft, Plus, Clock, CheckCircle, AlertCircle } from "lucide-react";
import { SHARED_TRANSLATIONS } from "@ayursutra/shared-i18n";
import { AudioPlayButton } from "../components/AudioPlayButton";
import { patientApi, DpdpTicket } from "../services/api";

interface DpdpRightsScreenProps {
  currentLang: string;
  audioMode: boolean;
  onBack: () => void;
}

export const DpdpRightsScreen: React.FC<DpdpRightsScreenProps> = ({
  currentLang,
  audioMode,
  onBack,
}) => {
  const [tickets, setTickets] = useState<DpdpTicket[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [requestType, setRequestType] = useState("ACCESS");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const t = (key: string, defaultText: string) =>
    SHARED_TRANSLATIONS[key]?.[currentLang] || SHARED_TRANSLATIONS[key]?.["en"] || defaultText;

  const loadTickets = async () => {
    setLoading(true);
    try {
      const res = await patientApi.getDpdpRequests();
      setTickets(res || []);
    } catch (err: any) {
      // ignore in offline/demo mode
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTickets();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!description.trim()) {
      setError("Please describe your request details.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const ticket = await patientApi.submitDpdpRequest(requestType, description.trim());
      setSuccessMsg(`Ticket created: ${ticket.ticket_no}. Acknowledgment SLA is 72 hours.`);
      setShowModal(false);
      setDescription("");
      loadTickets();
    } catch (err: any) {
      setError(err.message || "Failed to submit request.");
    } finally {
      setSubmitting(false);
    }
  };

  const audioPrompt = t(
    "audio.rights_screen",
    "View your privacy rights, request data correction, or submit a grievance under the DPDP Act."
  );

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-6">
      {/* Audio Guidance Bar */}
      <div className="bg-ayur-raised/60 rounded-2xl p-4 border border-ayur-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs sm:text-sm text-ayur-dark font-medium">
          <span>{audioPrompt}</span>
        </div>
        <AudioPlayButton textToSpeak={audioPrompt} lang={currentLang} compact />
      </div>

      <div className="bg-white rounded-3xl p-6 sm:p-8 shadow-sm border border-ayur-border space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="p-2 rounded-xl text-ayur-muted hover:text-ayur-dark hover:bg-ayur-raised transition-colors"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <div>
              <h2 className="text-xl font-bold text-ayur-dark flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-ayur-primary" />
                <span>{t("rights.title", "DPDP Rights & Grievance Desk")}</span>
              </h2>
              <p className="text-xs text-ayur-muted">
                {t("rights.subtitle", "Statutory Data Principal Rights under Digital Personal Data Protection Act 2023")}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              setShowModal(true);
              setSuccessMsg(null);
              setError(null);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 bg-ayur-primary text-white rounded-xl text-xs font-semibold hover:bg-ayur-dark active:scale-95 transition-all shadow-sm"
          >
            <Plus className="w-4 h-4" />
            <span>New Request</span>
          </button>
        </div>

        {successMsg && (
          <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center gap-2 text-xs text-emerald-800">
            <CheckCircle className="w-4 h-4 flex-shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        {/* 5 Statutory Rights Explanation Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <div className="p-3 bg-ayur-raised/30 rounded-xl border border-ayur-border space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-bold text-ayur-dark">
              <FileText className="w-4 h-4 text-ayur-primary" />
              <span>Right to Access Summary</span>
            </div>
            <p className="text-[11px] text-ayur-muted leading-relaxed">
              Obtain a comprehensive summary of personal health data and processed diagnoses.
            </p>
          </div>

          <div className="p-3 bg-ayur-raised/30 rounded-xl border border-ayur-border space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-bold text-ayur-dark">
              <UserX className="w-4 h-4 text-amber-600" />
              <span>Withdraw Optional Consent</span>
            </div>
            <p className="text-[11px] text-ayur-muted leading-relaxed">
              Opt-out of SMS reminders or research data sharing. Does not impact clinical care.
            </p>
          </div>

          <div className="p-3 bg-ayur-raised/30 rounded-xl border border-ayur-border space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-bold text-ayur-dark">
              <UserPlus className="w-4 h-4 text-blue-600" />
              <span>Nominate Representative</span>
            </div>
            <p className="text-[11px] text-ayur-muted leading-relaxed">
              Appoint a family member to exercise DPDP rights in case of death or incapacity.
            </p>
          </div>

          <div className="p-3 bg-ayur-raised/30 rounded-xl border border-ayur-border space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-bold text-ayur-dark">
              <MessageSquare className="w-4 h-4 text-red-600" />
              <span>Submit Grievance</span>
            </div>
            <p className="text-[11px] text-ayur-muted leading-relaxed">
              File a service or privacy grievance. Statutory resolution SLA is 30 days.
            </p>
          </div>
        </div>

        {/* Statutory Retention Note */}
        <div className="p-3 bg-amber-50/70 border border-amber-200 rounded-xl text-[11px] text-amber-900 leading-relaxed">
          <strong>Statutory Clinical Record Retention:</strong> Under Indian medical council regulations and clinical establishment acts, signed prescriptions and medical notes must be retained for the statutory period (typically 3–5 years).
        </div>

        {/* Active Tickets List */}
        <div className="pt-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-ayur-dark mb-3 flex items-center gap-1.5">
            <Clock className="w-4 h-4 text-ayur-muted" />
            <span>Active Request Tickets & SLAs</span>
          </h3>

          {tickets.length === 0 ? (
            <div className="p-6 text-center bg-ayur-raised/20 rounded-2xl border border-dashed border-ayur-border text-xs text-ayur-muted">
              No active DPDP requests submitted for this account.
            </div>
          ) : (
            <div className="space-y-2">
              {tickets.map((t) => (
                <div key={t.id} className="p-3 bg-white rounded-xl border border-ayur-border shadow-xs flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-ayur-dark">{t.ticket_no}</span>
                      <span className="text-[10px] font-semibold uppercase px-2 py-0.5 rounded bg-blue-50 text-blue-700">
                        {t.request_type}
                      </span>
                    </div>
                    <div className="text-[11px] text-ayur-muted mt-0.5">
                      Target SLA Resolution: {new Date(t.due_at).toLocaleDateString()} (Ceiling: 30 days)
                    </div>
                  </div>
                  <span className="text-xs font-bold px-2 py-1 rounded bg-amber-100 text-amber-800">
                    {t.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Ticket Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl p-6 max-w-md w-full shadow-xl border border-ayur-border space-y-4">
            <h3 className="text-base font-bold text-ayur-dark">Submit Statutory DPDP Request</h3>

            {error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-ayur-dark mb-1">Request Type</label>
                <select
                  value={requestType}
                  onChange={(e) => setRequestType(e.target.value)}
                  className="w-full px-3 py-2 bg-ayur-raised/40 border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none"
                >
                  <option value="ACCESS">Right to Access Medical Summary</option>
                  <option value="CORRECTION">Correction of Demographic Data</option>
                  <option value="CONSENT_WITHDRAWAL">Withdraw Optional Reminders/Research Consent</option>
                  <option value="NOMINATION">Nominate Health Representative</option>
                  <option value="GRIEVANCE">Submit Service Grievance</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-ayur-dark mb-1">Description / Request Details</label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Provide details about your request..."
                  className="w-full px-3 py-2 bg-ayur-raised/40 border border-ayur-border rounded-xl text-xs font-medium text-ayur-dark outline-none focus:border-ayur-primary"
                  required
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="flex-1 py-2.5 px-3 bg-ayur-raised text-ayur-dark rounded-xl font-semibold text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-2 py-2.5 px-4 bg-ayur-primary text-white rounded-xl font-bold text-xs"
                >
                  {submitting ? "Submitting..." : "Submit Ticket"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
