import React, { useEffect, useState, useCallback } from "react";
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  Sparkles,
  AlertCircle,
  Stethoscope,
  RefreshCw,
} from "lucide-react";
import { DirectProcedureItem, DirectSlotsResponse, FamilyMember, patientApi } from "../services/api";

interface DirectPanchakarmaBookingScreenProps {
  currentLang: string;
  members: FamilyMember[];
  initialMember?: Partial<FamilyMember> | null;
  onBack: () => void;
  onBookedSuccess: () => void;
  onBookDoctorConsult: () => void;
  onRegisterNewPatient?: () => void;
}

export const DirectPanchakarmaBookingScreen: React.FC<DirectPanchakarmaBookingScreenProps> = ({
  members,
  initialMember,
  onBack,
  onBookedSuccess,
  onBookDoctorConsult,
  onRegisterNewPatient,
}) => {
  const todayIso = new Date().toISOString().split("T")[0];

  const [selectedMemberId, setSelectedMemberId] = useState<string>(
    initialMember?.id || members[0]?.id || ""
  );
  const [procedures, setProcedures] = useState<DirectProcedureItem[]>([]);
  const [timingsInfo, setTimingsInfo] = useState<DirectSlotsResponse["hospital_timings"] | null>(null);
  const [selectedProc, setSelectedProc] = useState<string>("ABHYANGA");
  const [targetDate, setTargetDate] = useState<string>(todayIso);
  const [sittingsCount, setSittingsCount] = useState<number>(1);
  const [genderPref, setGenderPref] = useState<string>("ANY");
  const [notes, setNotes] = useState<string>("");

  const [slotsData, setSlotsData] = useState<DirectSlotsResponse | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<string>("");
  const [loadingProcs, setLoadingProcs] = useState<boolean>(true);
  const [loadingSlots, setLoadingSlots] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [confirmedResult, setConfirmedResult] = useState<any | null>(null);

  useEffect(() => {
    if (initialMember?.id) {
      setSelectedMemberId(initialMember.id);
    } else if (!selectedMemberId && members.length > 0) {
      setSelectedMemberId(members[0].id);
    }
  }, [initialMember?.id, members, selectedMemberId]);

  useEffect(() => {
    setLoadingProcs(true);
    patientApi
      .getDirectProcedures()
      .then((res) => {
        setProcedures(res.procedures || []);
        setTimingsInfo(res.hospital_timings || null);
        const firstDirect = (res.procedures || []).find((p) => p.allow_direct_booking);
        if (firstDirect) setSelectedProc(firstDirect.code);
      })
      .catch((err) => setErrorMsg(err?.message || "Unable to load Panchakarma therapies."))
      .finally(() => setLoadingProcs(false));
  }, []);

  const loadAvailableSlots = useCallback(async (clearError = true) => {
    if (!selectedProc || !targetDate) return;
    setLoadingSlots(true);
    if (clearError) setErrorMsg(null);
    setSelectedSlot("");
    try {
      const data = await patientApi.getDirectSlots({
        procedure_code: selectedProc,
        target_date: targetDate,
        therapist_gender_pref: genderPref === "ANY" ? undefined : genderPref,
        family_member_id: selectedMemberId || undefined,
      });
      setSlotsData(data);
      if (data.hospital_timings) setTimingsInfo(data.hospital_timings);
    } catch (err: any) {
      setErrorMsg(err?.message || "Unable to check available room slots.");
      setSlotsData(null);
    } finally {
      setLoadingSlots(false);
    }
  }, [selectedProc, targetDate, genderPref, selectedMemberId]);

  useEffect(() => {
    loadAvailableSlots(true);
  }, [loadAvailableSlots]);

  const currentProc = procedures.find((p) => p.code === selectedProc);

  const handleConfirmBooking = async () => {
    if (!selectedSlot) {
      setErrorMsg("Please select an available time slot first.");
      return;
    }
    if (!selectedMemberId) {
      setErrorMsg("Please select or register a patient profile before booking.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const res = await patientApi.bookDirectPanchakarma({
        family_member_id: selectedMemberId,
        procedure_code: selectedProc,
        session_date: targetDate,
        start_time: selectedSlot,
        sittings_count: sittingsCount,
        therapist_gender_pref: genderPref === "ANY" ? undefined : genderPref,
        notes: notes.trim() || undefined,
      });
      setConfirmedResult(res);
    } catch (err: any) {
      setErrorMsg(err?.message || "Selected slot could not be reserved.");
      await loadAvailableSlots(false);
    } finally {
      setSubmitting(false);
    }
  };

  if (confirmedResult) {
    const first = confirmedResult.sessions?.[0];
    return (
      <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-5">
        <div className="bg-white rounded-3xl p-6 border-2 border-emerald-500/50 shadow-sm space-y-4">
          <div className="flex items-center gap-3 text-emerald-700">
            <CheckCircle2 className="w-8 h-8 shrink-0" />
            <div>
              <h2 className="text-lg font-extrabold">Panchakarma Slot Confirmed!</h2>
              <p className="text-xs text-ayur-muted">
                Course ID: <strong className="font-mono">{confirmedResult.course_id}</strong> · No doctor queue needed
              </p>
            </div>
          </div>

          {first && (
            <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 space-y-2 text-xs">
              <div className="font-bold text-sm text-emerald-900">
                {confirmedResult.procedure_name} · Sitting #{first.sitting_number}
              </div>
              <div className="text-emerald-800 space-y-1">
                <div>
                  <strong>Date &amp; Time:</strong> {first.session_date} at {first.start_time}–{first.end_time}
                </div>
                <div>
                  <strong>Suite Assigned:</strong> {first.room_name}
                </div>
                <div>
                  <strong>Therapist:</strong> {first.therapist_name}
                </div>
                <div>
                  <strong>Session Timing:</strong> {first.planned_duration_minutes}m therapy + {first.planned_bath_minutes}m bath + {first.planned_cleaning_minutes}m room sanitizing
                </div>
              </div>
              {first.next_step && (
                <div className="pt-2 border-t border-emerald-200 text-emerald-950 font-semibold">
                  What to do next: {first.next_step}
                </div>
              )}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onBookedSuccess}
              className="flex-1 py-3 px-4 rounded-xl bg-ayur-primary text-white text-xs font-bold cursor-pointer"
            >
              View Progress &amp; Schedule
            </button>
            <button
              type="button"
              onClick={onBack}
              className="py-3 px-4 rounded-xl bg-ayur-raised text-ayur-dark text-xs font-bold cursor-pointer"
            >
              Back to Home
            </button>
          </div>
        </div>
      </div>
    );
  }

  const morningSlots = (slotsData?.slots || []).filter((s) => s.period === "MORNING");
  const afternoonSlots = (slotsData?.slots || []).filter((s) => s.period !== "MORNING");

  return (
    <div className="max-w-xl mx-auto p-4 sm:p-6 space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-bold text-ayur-primary hover:text-ayur-dark cursor-pointer"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Back to Family Hub</span>
      </button>

      <div className="bg-white rounded-3xl p-5 border border-ayur-border shadow-xs space-y-2">
        <div className="flex items-center gap-2 text-ayur-dark">
          <Sparkles className="w-5 h-5 text-ayur-primary" />
          <h2 className="text-lg font-bold">Book Panchakarma Slot Directly</h2>
        </div>
        <p className="text-xs text-ayur-muted">
          Choose an available room slot directly for wellness and external Panchakarma therapies without waiting for an OPD consultation.
        </p>
        {timingsInfo && (
          <div className="flex flex-wrap gap-1.5 pt-1 text-[11px]">
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold">
              Open: {timingsInfo.open_time}–{timingsInfo.close_time}
            </span>
            {timingsInfo.break_start && timingsInfo.break_end && (
              <span className="px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                Lunch Break (Closed): {timingsInfo.break_start}–{timingsInfo.break_end}
              </span>
            )}
            <span className="px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-semibold">
              {timingsInfo.default_duration_minutes}m Therapy + {timingsInfo.fixed_cleaning_minutes}m Room Cleaning
            </span>
          </div>
        )}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="bg-white rounded-3xl p-5 border border-ayur-border space-y-4 text-xs">
        {/* Patient Profile */}
        {members.length > 0 ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="font-bold text-ayur-dark">Select Patient</span>
              {onRegisterNewPatient && (
                <button
                  type="button"
                  onClick={onRegisterNewPatient}
                  className="text-[11px] font-bold text-ayur-primary hover:underline cursor-pointer"
                >
                  + Register New Patient
                </button>
              )}
            </div>
            <select
              value={selectedMemberId}
              onChange={(e) => setSelectedMemberId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-ayur-border bg-white text-ayur-dark font-semibold"
            >
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.age} yrs · {m.gender}) {m.uhid ? `· ${m.uhid}` : ""}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <span className="font-semibold">No patient registered yet. Register the patient first to book a therapy slot.</span>
            {onRegisterNewPatient && (
              <button
                type="button"
                onClick={onRegisterNewPatient}
                className="px-4 py-2 rounded-xl bg-ayur-primary text-white text-xs font-bold shrink-0 cursor-pointer"
              >
                Register New Patient
              </button>
            )}
          </div>
        )}

        {/* Therapy Selection */}
        <div className="space-y-2">
          <span className="block font-bold text-ayur-dark">Choose Panchakarma Therapy</span>
          {loadingProcs ? (
            <div className="text-ayur-muted">Loading therapies...</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {procedures.map((p) => {
                const selected = selectedProc === p.code;
                return (
                  <button
                    key={p.code}
                    type="button"
                    onClick={() => setSelectedProc(p.code)}
                    className={`p-3 rounded-2xl border text-left transition-all cursor-pointer ${
                      selected
                        ? "border-ayur-primary bg-emerald-50/70 ring-1 ring-ayur-primary"
                        : "border-ayur-border bg-[#fbfcfa] hover:border-ayur-primary/60"
                    }`}
                  >
                    <div className="font-bold text-ayur-dark">{p.name_en}</div>
                    <div className="text-[11px] text-ayur-muted mt-0.5">
                      {p.therapy_minutes}m therapy + {p.bath_minutes}m bath + {p.cleaning_minutes}m clean
                    </div>
                    <div className="mt-1">
                      {p.allow_direct_booking ? (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                          Direct Slot Booking Ready
                        </span>
                      ) : (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                          Requires Doctor Checkup First
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {currentProc && !currentProc.allow_direct_booking ? (
          <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 space-y-2.5 text-amber-950">
            <div className="font-bold flex items-center gap-1.5">
              <Stethoscope className="w-4 h-4 text-amber-700" />
              <span>Doctor Consultation Required for {currentProc.name_en}</span>
            </div>
            <p className="text-[11px]">
              Internal detox therapies require vitals screening and physician fitness approval before booking a room.
            </p>
            <button
              type="button"
              onClick={onBookDoctorConsult}
              className="px-4 py-2 rounded-xl bg-amber-700 text-white font-bold cursor-pointer"
            >
              Book Doctor Consultation Instead
            </button>
          </div>
        ) : (
          <>
            {/* Date, Sittings & Therapist Gender Pref */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <label className="space-y-1">
                <span className="font-bold text-ayur-dark">Preferred Date</span>
                <input
                  type="date"
                  min={todayIso}
                  value={targetDate}
                  onChange={(e) => setTargetDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-ayur-border"
                />
              </label>
              <label className="space-y-1">
                <span className="font-bold text-ayur-dark">Number of Days</span>
                <select
                  value={sittingsCount}
                  onChange={(e) => setSittingsCount(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl border border-ayur-border bg-white"
                >
                  {[1, 2, 3, 5, 7].map((n) => (
                    <option key={n} value={n}>
                      {n === 1 ? "Single Sitting (Today/Date)" : `${n} Daily Sittings`}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-bold text-ayur-dark">Therapist Preference</span>
                <select
                  value={genderPref}
                  onChange={(e) => setGenderPref(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-ayur-border bg-white"
                >
                  <option value="ANY">Hospital Match (Same Gender/Any)</option>
                  <option value="FEMALE">Female Therapist</option>
                  <option value="MALE">Male Therapist</option>
                </select>
              </label>
            </div>

            {/* Saved Patient Availability & Quick Matching Date Jump */}
            {slotsData?.patient_availability && (
              <div className="p-3 rounded-2xl bg-ayur-raised/70 border border-ayur-border space-y-2 text-[11px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-ayur-dark">
                    Your Saved Availability:{" "}
                    <span className="text-ayur-primary">
                      {slotsData.patient_availability.available_days.join(", ")} · {slotsData.patient_availability.preferred_start_time}–{slotsData.patient_availability.preferred_end_time}
                    </span>
                  </span>
                  {slotsData.patient_availability.blocked_dates.length > 0 && (
                    <span className="text-ayur-muted">
                      Blocked: {slotsData.patient_availability.blocked_dates.join(", ")}
                    </span>
                  )}
                </div>
                {(slotsData.next_matching_dates?.length ?? 0) > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-ayur-muted">Quick-pick matching dates:</span>
                    {slotsData.next_matching_dates!.slice(0, 5).map((d) => (
                      <button
                        key={d.date}
                        type="button"
                        onClick={() => setTargetDate(d.date)}
                        className={`px-2 py-0.5 rounded-lg border text-[10px] font-bold cursor-pointer ${
                          targetDate === d.date
                            ? "bg-ayur-primary text-white border-ayur-primary"
                            : "bg-white text-ayur-dark border-ayur-border hover:border-ayur-primary"
                        }`}
                      >
                        {d.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {slotsData?.availability_warning && (
              <div className="p-3 rounded-2xl bg-amber-50 border border-amber-200 text-amber-950 text-[11px] flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <span>{slotsData.availability_warning}</span>
                </div>
                {(slotsData.next_matching_dates?.length ?? 0) > 0 && (
                  <button
                    type="button"
                    onClick={() => setTargetDate(slotsData.next_matching_dates![0].date)}
                    className="px-2.5 py-1 rounded-lg bg-amber-700 text-white font-bold text-[10px] cursor-pointer shrink-0"
                  >
                    Jump to {slotsData.next_matching_dates![0].label}
                  </button>
                )}
              </div>
            )}

            {/* Available Time Slots */}
            <div className="space-y-2.5 pt-2 border-t border-ayur-border">
              <div className="flex items-center justify-between">
                <span className="font-bold text-ayur-dark flex items-center gap-1.5">
                  <Calendar className="w-4 h-4 text-ayur-primary" />
                  <span>
                    Available Slots on {targetDate} ({slotsData?.summary?.open_time_windows ?? 0} windows across {slotsData?.summary?.total_rooms ?? 6} rooms)
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => loadAvailableSlots(true)}
                  className="p-1.5 rounded-lg bg-ayur-raised text-ayur-dark cursor-pointer"
                  title="Refresh slots"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${loadingSlots ? "animate-spin" : ""}`} />
                </button>
              </div>

              {loadingSlots ? (
                <div className="p-4 text-center text-ayur-muted">Checking 6-room availability...</div>
              ) : !(slotsData?.slots?.length) ? (
                <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 text-center">
                  No open slots remaining on {targetDate} (or hospital closed/on break). Please pick another date.
                </div>
              ) : (
                <div className="space-y-3">
                  {morningSlots.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-bold text-ayur-muted uppercase">Morning (Before Break)</div>
                      <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                        {morningSlots.map((sl) => (
                          <button
                            key={sl.start_time}
                            type="button"
                            onClick={() => setSelectedSlot(sl.start_time)}
                            className={`p-2 rounded-xl border text-center cursor-pointer transition-all ${
                              selectedSlot === sl.start_time
                                ? "bg-ayur-primary text-white border-ayur-primary shadow-sm"
                                : sl.matches_patient_pref === false
                                ? "bg-amber-50/70 border-amber-200 hover:border-amber-400 text-ayur-dark"
                                : "bg-[#fbfcfa] border-ayur-border hover:border-ayur-primary text-ayur-dark"
                            }`}
                          >
                            <div className="font-mono font-bold text-xs">{sl.start_time}–{sl.room_block_end_time}</div>
                            <div className="text-[10px] opacity-80">{sl.available_room_count} room(s) free</div>
                            {slotsData?.patient_availability && (
                              <div
                                className={`text-[9px] font-bold mt-0.5 ${
                                  selectedSlot === sl.start_time
                                    ? "text-white/90"
                                    : sl.matches_patient_pref === false
                                    ? "text-amber-700"
                                    : "text-emerald-700"
                                }`}
                              >
                                {sl.matches_patient_pref === false ? "Outside pref" : "Fits pref"}
                              </div>
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {afternoonSlots.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-bold text-ayur-muted uppercase">Afternoon (After Break · Until Closing)</div>
                      <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                        {afternoonSlots.map((sl) => (
                          <button
                            key={sl.start_time}
                            type="button"
                            onClick={() => setSelectedSlot(sl.start_time)}
                            className={`p-2 rounded-xl border text-center cursor-pointer transition-all ${
                              selectedSlot === sl.start_time
                                ? "bg-ayur-primary text-white border-ayur-primary shadow-sm"
                                : sl.matches_patient_pref === false
                                ? "bg-amber-50/70 border-amber-200 hover:border-amber-400 text-ayur-dark"
                                : "bg-[#fbfcfa] border-ayur-border hover:border-ayur-primary text-ayur-dark"
                            }`}
                          >
                            <div className="font-mono font-bold text-xs">{sl.start_time}–{sl.room_block_end_time}</div>
                            <div className="text-[10px] opacity-80">{sl.available_room_count} room(s) free</div>
                            {slotsData?.patient_availability && (
                              <div
                                className={`text-[9px] font-bold mt-0.5 ${
                                  selectedSlot === sl.start_time
                                    ? "text-white/90"
                                    : sl.matches_patient_pref === false
                                    ? "text-amber-700"
                                    : "text-emerald-700"
                                }`}
                              >
                                {sl.matches_patient_pref === false ? "Outside pref" : "Fits pref"}
                              </div>
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            <label className="block space-y-1">
              <span className="font-bold text-ayur-dark">Optional Note (e.g. knee pain area / preferred oil comfort)</span>
              <input
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Any comfort note for your therapist..."
                className="w-full px-3 py-2 rounded-xl border border-ayur-border"
              />
            </label>

            <button
              type="button"
              disabled={!selectedSlot || submitting}
              onClick={handleConfirmBooking}
              className="w-full py-3.5 rounded-2xl bg-ayur-primary hover:bg-ayur-dark disabled:opacity-45 text-white font-extrabold text-sm flex items-center justify-center gap-2 cursor-pointer"
            >
              <Clock className="w-4 h-4" />
              <span>
                {submitting
                  ? "Confirming Suite & Therapist..."
                  : selectedSlot
                    ? `Confirm Panchakarma Slot · ${selectedSlot} (${sittingsCount} day)`
                    : "Select an Open Time Slot Above"}
              </span>
            </button>
          </>
        )}
      </div>
    </div>
  );
};
