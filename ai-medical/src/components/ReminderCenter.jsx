import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bell,
  BellRing,
  CalendarDays,
  Check,
  Clock3,
  FileText,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import {
  createReminder,
  createRemindersFromAnalysis,
  deleteNotification,
  deleteReminder,
  fetchNotifications,
  fetchPushConfig,
  fetchReminders,
  markNotificationRead,
  removePushSubscriptions,
  savePushSubscription,
  setReminderEnabled,
  translateUiStrings,
} from "../services/api";

const REMINDER_UI_STRINGS = {
  title: "Smart Medical Reminders",
  subtitle: "Review Gemini's visual extraction, confirm schedules yourself, and manage alerts.",
  enablePush: "Enable browser push",
  disablePush: "Disable browser push",
  notificationCenter: "Notification center",
  unread: "unread",
  filterCategory: "Category",
  allNotifications: "All notifications",
  medicine: "Medicine",
  appointments: "Appointments",
  medicalTests: "Medical tests",
  followUps: "Follow-ups",
  analysis: "Analysis",
  analysisNotificationTitle: "Medical document analysis complete",
  analysisNotificationBody: "Your document analysis is ready to review.",
  markAllRead: "Mark all read",
  noNotifications: "No notifications yet. Reminder alerts and analysis-complete messages will appear here.",
  yourReminders: "Your reminders",
  active: "active",
  noReminders: "No reminders yet. Confirm a schedule below or add an appointment/test.",
  pause: "Pause",
  resume: "Resume",
  prescriptionReview: "Review prescription extraction",
  verifyBeforeScheduling: "Gemini Vision · verify before scheduling",
  confirmCreateMedicine: "Confirm & Create Medicine Reminder",
  followUpFound: "Explicit follow-up instructions found",
  addAppointmentTest: "Add appointment or medical test",
  appointment: "Doctor appointment",
  medicalTest: "Medical test",
  createReminder: "Create reminder",
  completed: "Completed",
  reminderType: "Reminder type",
  doctorAppointment: "Doctor / appointment",
  testName: "Test name",
  clinicHospital: "Clinic / hospital",
  locationOptional: "Location (optional)",
  dateTime: "Date & time",
  reminderLeadTime: "Reminder lead time",
  atEventTime: "At event time",
  minutesBefore: "15 minutes before",
  hourBefore: "1 hour before",
  dayBefore: "1 day before",
  notesInstructions: "Notes or instructions",
  confirmAppointment: "I confirm this appointment/test and reminder date.",
  categoryAppointment: "Appointment",
  categoryMedicalTest: "Medical test",
  categoryMedicine: "Medicine",
  categoryFollowUp: "Follow-up",
  categoryAnalysis: "Analysis",
  categoryLabel: "Category",
  deleteNotification: "Delete notification",
  sourceDocument: "Original uploaded document",
  missingOriginalUpload: "The original upload is not stored with analysis history. Re-upload it to compare the visual extraction before creating a reminder.",
  uncertainVerify: "Uncertain — verify",
  visualConfidence: "Visual confidence",
  originalExtractedText: "Original extracted text",
  noLegibleText: "No legible original text was returned.",
  medicineName: "Medicine name",
  verifiedDosage: "Dosage as verified",
  documentedFrequency: "Frequency (documented)",
  duration: "Duration",
  foodInstruction: "Food instruction",
  startDate: "Start date",
  endDate: "End date",
  repeatSchedule: "Repeat schedule",
  everyDay: "Every day",
  selectedWeekdays: "Selected weekdays",
  customSelectedDays: "Custom selected days",
  exactTimes: "Exact reminder times (set manually)",
  addTime: "Add time",
  confirmMedicine: "I verified the medicine, dosage, dates, and exact reminder times against the original prescription or with my clinician.",
  followUpDirections: "Gemini detected these instructions visually. Choose a date and time, and confirm it from the original document before scheduling.",
  writtenDate: "Written date",
  noExplicitDate: "No explicit date detected",
  context: "Context",
  verify: "Verify",
  confirmedDateTime: "Confirmed date and time",
  confirmFollowUp: "I checked this follow-up against the original document and confirm this date.",
  saveFollowUp: "Confirm follow-up reminder",
};

const WEEKDAYS = [
  ["Mon", 0],
  ["Tue", 1],
  ["Wed", 2],
  ["Thu", 3],
  ["Fri", 4],
  ["Sat", 5],
  ["Sun", 6],
];

function categoryLabel(category, strings) {
  const labels = {
    appointment: strings.categoryAppointment,
    medical_test: strings.categoryMedicalTest,
    medicine: strings.categoryMedicine,
    follow_up: strings.categoryFollowUp,
    analysis: strings.categoryAnalysis,
  };
  return labels[category] || category.replaceAll("_", " ");
}

function localDateTimeValue(date = new Date()) {
  const adjusted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return adjusted.toISOString().slice(0, 16);
}

function decodeBase64Url(value) {
  const padding = "=".repeat((4 - (value.length % 4)) % 4);
  const base64 = (value + padding).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(window.atob(base64), (char) => char.charCodeAt(0));
}

function isoDateOrEmpty(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value || "") ? value : "";
}

function EmptyStatus({ children }) {
  return <div className="reminder-empty-state">{children}</div>;
}

export default function ReminderCenter({
  analysis = null,
  file = null,
  imagePreviewUrl = null,
  onOpenReport,
  languageCode = "en",
  visionProvider = "gemini",
}) {
  const [reminders, setReminders] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [edits, setEdits] = useState({});
  const [selectedDays, setSelectedDays] = useState({});
  const [confirmMedicine, setConfirmMedicine] = useState({});
  const [followUpDates, setFollowUpDates] = useState({});
  const [followUpConfirm, setFollowUpConfirm] = useState({});
  const [manualKind, setManualKind] = useState("appointment");
  const [manualForm, setManualForm] = useState({
    title: "",
    location: "",
    notes: "",
    scheduledAt: "",
    leadMinutes: "15",
  });
  const [manualConfirmed, setManualConfirmed] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [pushEnabled, setPushEnabled] = useState(false);
  const [filterCategory, setFilterCategory] = useState("all");
  const [bulkPreviewOpen, setBulkPreviewOpen] = useState(false);
  const [bulkDrafts, setBulkDrafts] = useState([]);
  const [bulkVerified, setBulkVerified] = useState(false);
  const [uiStrings, setUiStrings] = useState(REMINDER_UI_STRINGS);

  useEffect(() => {
    let active = true;
    if (!languageCode || languageCode === "en") {
      Promise.resolve(REMINDER_UI_STRINGS).then((strings) => {
        if (active) setUiStrings(strings);
      });
      return () => {
        active = false;
      };
    }
    translateUiStrings(REMINDER_UI_STRINGS, languageCode, visionProvider)
      .then((result) => {
        if (active) setUiStrings(result.strings || REMINDER_UI_STRINGS);
      })
      .catch(() => {
        if (active) setUiStrings(REMINDER_UI_STRINGS);
      });
    return () => {
      active = false;
    };
  }, [languageCode, visionProvider]);

  const pdfPreviewUrl = useMemo(() => {
    if (!file || file.type !== "application/pdf") return null;
    return URL.createObjectURL(file);
  }, [file]);

  useEffect(() => {
    return () => {
      if (pdfPreviewUrl) URL.revokeObjectURL(pdfPreviewUrl);
    };
  }, [pdfPreviewUrl]);

  const fetchData = useCallback(async () => {
    const [reminderItems, notificationResult] = await Promise.all([
      fetchReminders(),
      fetchNotifications({
        category: filterCategory === "all" ? undefined : filterCategory,
      }),
    ]);
    return { reminderItems, notificationResult };
  }, [filterCategory]);

  const reload = useCallback(async () => {
    const { reminderItems, notificationResult } = await fetchData();
    setReminders(reminderItems);
    setNotifications(notificationResult.items || []);
    setUnreadCount(notificationResult.unread_count || 0);
  }, [fetchData]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const { reminderItems, notificationResult } = await fetchData();
        if (!active) return;
        setReminders(reminderItems);
        setNotifications(notificationResult.items || []);
        setUnreadCount(notificationResult.unread_count || 0);
      } catch (err) {
        if (active) setError(err.message || "Could not load reminders.");
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [fetchData]);

  useEffect(() => {
    let active = true;
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.getRegistration("/").then(async (registration) => {
        const subscription = await registration?.pushManager.getSubscription();
        if (active) setPushEnabled(Boolean(subscription));
      }).catch(() => {
        if (active) setPushEnabled(false);
      });
    }
    return () => {
      active = false;
    };
  }, []);

  const updateMedicine = (index, key, value, medicine) => {
    setEdits((current) => ({
      ...current,
      [index]: {
        ...current[index],
        ...(current[index] || {
          name: medicine.uncertain ? "" : medicine.name || "",
          dosage: medicine.uncertain ? "" : medicine.dosage || "",
          frequency: medicine.uncertain ? "" : medicine.frequency || "",
          duration: medicine.uncertain ? "" : medicine.duration || "",
          foodInstruction: medicine.uncertain ? "" : medicine.food_instruction || "",
          startDate: medicine.uncertain ? "" : isoDateOrEmpty(medicine.start_date),
          endDate: medicine.uncertain ? "" : isoDateOrEmpty(medicine.end_date),
          times: !medicine.uncertain && medicine.schedule?.times?.length ? [...medicine.schedule.times] : [""],
          repeat: "daily",
        }),
        [key]: value,
      },
    }));
  };

  const medicineEdit = (index, medicine) => edits[index] || {
    name: medicine.uncertain ? "" : medicine.name || "",
    dosage: medicine.uncertain ? "" : medicine.dosage || "",
    frequency: medicine.uncertain ? "" : medicine.frequency || "",
    duration: medicine.uncertain ? "" : medicine.duration || "",
    foodInstruction: medicine.uncertain ? "" : medicine.food_instruction || "",
    startDate: medicine.uncertain ? "" : isoDateOrEmpty(medicine.start_date),
    endDate: medicine.uncertain ? "" : isoDateOrEmpty(medicine.end_date),
    times: !medicine.uncertain && medicine.schedule?.times?.length ? [...medicine.schedule.times] : [""],
    repeat: "daily",
  };

  function openBulkReminderPreview() {
    if (!analysis?.medicines?.length) return;
    const drafts = analysis.medicines.map((med, index) => {
      const parsedTimes = med.schedule?.times?.length ? med.schedule.times : ["08:00"];
      return {
        index,
        name: med.name || med.source_text || `Medicine ${index + 1}`,
        dosage: med.dosage || "",
        withFood: med.schedule?.with_food || med.food_instruction || "",
        durationDays: med.schedule?.duration_days || 7,
        asNeeded: Boolean(med.schedule?.as_needed),
        times: med.schedule?.as_needed && !med.schedule?.times?.length ? [] : [...parsedTimes],
        // Flag invented defaults so the user must review them explicitly.
        needsReview: !med.schedule?.times?.length || !med.schedule?.duration_days || Boolean(med.uncertain),
      };
    });
    setBulkDrafts(drafts);
    setBulkVerified(false);
    setBulkPreviewOpen(true);
    setError("");
    setSuccess("");
  }

  function updateBulkDraftTime(medIdx, timeIdx, value) {
    setBulkDrafts((prev) =>
      prev.map((item, idx) => {
        if (idx !== medIdx) return item;
        const nextTimes = [...item.times];
        nextTimes[timeIdx] = value;
        return { ...item, times: nextTimes };
      })
    );
  }

  function addBulkDraftTime(medIdx) {
    setBulkDrafts((prev) =>
      prev.map((item, idx) =>
        idx === medIdx ? { ...item, times: [...item.times, "08:00"] } : item
      )
    );
  }

  function removeBulkDraftTime(medIdx, timeIdx) {
    setBulkDrafts((prev) =>
      prev.map((item, idx) =>
        idx === medIdx
          ? { ...item, times: item.times.filter((_, tIdx) => tIdx !== timeIdx) }
          : item
      )
    );
  }

  async function confirmBulkReminders() {
    if (!analysis?.analysis_id) {
      setError("Analysis ID is missing. Re-run the document analysis to schedule all medicines.");
      return;
    }
    setBusy("bulk-medicines");
    setError("");
    setSuccess("");
    try {
      const payload = {
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        confirmed: bulkVerified,
        medicines: bulkDrafts.map((draft) => ({
          index: draft.index,
          times: draft.times.filter(Boolean),
          duration_days: Number(draft.durationDays) || 7,
        })),
      };
      const created = await createRemindersFromAnalysis(analysis.analysis_id, payload);
      setSuccess(`Created ${created.length} medicine reminder(s) from this analysis.`);
      setBulkPreviewOpen(false);
      await reload();
    } catch (err) {
      setError(err.message || "Could not create reminders from analysis.");
    } finally {
      setBusy("");
    }
  }

  async function createMedicineReminder(index, medicine) {
    const value = medicineEdit(index, medicine);
    const times = (value.times || []).filter(Boolean);
    if (!value.name.trim() || !value.dosage.trim() || !value.startDate || !value.endDate || !times.length) {
      setError("Enter and verify the medicine name, dosage, schedule time(s), start date, and end date.");
      return;
    }
    if (!confirmMedicine[index]) {
      setError("Confirm that you checked every schedule detail against the original prescription.");
      return;
    }
    setBusy(`medicine-${index}`);
    setError("");
    setSuccess("");
    try {
      await createReminder({
        category: "medicine",
        title: value.name,
        details: {
          dosage: value.dosage,
          frequency: value.frequency,
          duration: value.duration,
          food_instruction: value.foodInstruction,
          source_text: medicine.source_text,
          uncertainty_reason: medicine.uncertainty_reason,
          notification_body: `${value.dosage}${value.foodInstruction ? ` · ${value.foodInstruction}` : ""}`,
        },
        analysis_id: analysis?.analysis_id || null,
        times,
        repeat: value.repeat,
        selected_days: selectedDays[index] || [],
        start_date: value.startDate,
        end_date: value.endDate,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        confirmed: true,
      });
      setSuccess(`Reminder saved for ${value.name}.`);
      setConfirmMedicine((current) => ({ ...current, [index]: false }));
      await reload();
    } catch (err) {
      setError(err.message || "Could not save this medicine reminder.");
    } finally {
      setBusy("");
    }
  }

  async function createFollowUpReminder(index, followUp) {
    const scheduleAt = followUpDates[index]?.scheduledAt;
    if (!scheduleAt || !followUpConfirm[index]) {
      setError("Choose the follow-up date and time, then confirm it against the document.");
      return;
    }
    setBusy(`follow-${index}`);
    setError("");
    setSuccess("");
    try {
      await createReminder({
        category: "follow_up",
        title: followUp.instruction,
        details: {
          source_context: followUp.source_context,
          written_date: followUp.date_text,
          uncertainty_reason: followUp.reason,
        },
        analysis_id: analysis?.analysis_id || null,
        scheduled_at: new Date(scheduleAt).toISOString(),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        confirmed: true,
      });
      setSuccess("Confirmed follow-up reminder saved.");
      await reload();
    } catch (err) {
      setError(err.message || "Could not save the follow-up reminder.");
    } finally {
      setBusy("");
    }
  }

  async function createManualReminder(event) {
    event.preventDefault();
    if (!manualConfirmed) {
      setError("Confirm the appointment or test details before saving.");
      return;
    }
    setBusy("manual");
    setError("");
    setSuccess("");
    try {
      await createReminder({
        category: manualKind,
        title: manualForm.title,
        details: {
          location: manualForm.location,
          notes: manualForm.notes,
          notification_body: manualForm.location,
        },
        scheduled_at: new Date(manualForm.scheduledAt).toISOString(),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        lead_minutes: Number(manualForm.leadMinutes) || 0,
        confirmed: true,
      });
      setSuccess(`${manualKind === "appointment" ? "Appointment" : "Medical test"} reminder saved.`);
      setManualForm({ title: "", location: "", notes: "", scheduledAt: "", leadMinutes: "15" });
      setManualConfirmed(false);
      await reload();
    } catch (err) {
      setError(err.message || "Could not create this reminder.");
    } finally {
      setBusy("");
    }
  }

  async function togglePush() {
    setBusy("push");
    setError("");
    setSuccess("");
    try {
      if (pushEnabled) {
        await removePushSubscriptions();
        const registration = await navigator.serviceWorker.getRegistration("/");
        const subscription = await registration?.pushManager.getSubscription();
        await subscription?.unsubscribe();
        setPushEnabled(false);
        setSuccess("Browser push notifications disabled.");
        return;
      }
      if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
        throw new Error("This browser does not support Web Push notifications.");
      }
      if (window.location.protocol !== "https:" && window.location.hostname !== "localhost" && window.location.hostname !== "127.0.0.1") {
        throw new Error("Browser push requires HTTPS.");
      }
      const config = await fetchPushConfig();
      if (!config.enabled || !config.public_key) {
        throw new Error("Web Push is not configured on the backend yet.");
      }
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        throw new Error("Notification permission was not granted.");
      }
      const registration = await navigator.serviceWorker.register("/sw.js");
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: decodeBase64Url(config.public_key),
      });
      await savePushSubscription(subscription.toJSON());
      setPushEnabled(true);
      setSuccess("Browser push notifications enabled.");
    } catch (err) {
      setError(err.message || "Could not configure browser notifications.");
    } finally {
      setBusy("");
    }
  }

  async function toggleReminder(reminder) {
    setBusy(reminder.id);
    try {
      await setReminderEnabled(reminder.id, !reminder.enabled);
      await reload();
    } catch (err) {
      setError(err.message || "Could not update this reminder.");
    } finally {
      setBusy("");
    }
  }

  async function removeReminder(reminderId) {
    setBusy(reminderId);
    try {
      await deleteReminder(reminderId);
      await reload();
    } catch (err) {
      setError(err.message || "Could not remove this reminder.");
    } finally {
      setBusy("");
    }
  }

  async function readAll() {
    try {
      await markNotificationRead();
      await reload();
    } catch (err) {
      setError(err.message || "Could not update notifications.");
    }
  }

  async function handleNotificationClick(notification) {
    if (!notification.read_at) {
      await markNotificationRead(notification.id);
      await reload();
    }
    if (notification.analysis_id && onOpenReport) onOpenReport(notification.analysis_id);
    if (notification.reminder_id) {
      document.getElementById(`reminder-${notification.reminder_id}`)?.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    }
  }

  async function removeNotification(notificationId) {
    try {
      await deleteNotification(notificationId);
      await reload();
    } catch (err) {
      setError(err.message || "Could not remove notification.");
    }
  }

  const activeImagePreview = imagePreviewUrl || pdfPreviewUrl;
  const isPdf = file?.type === "application/pdf";

  return (
    <div className="reminder-center">
      <header className="subpage-header-banner reminder-page-header">
        <div>
          <h2>{uiStrings.title}</h2>
          <p>{uiStrings.subtitle}</p>
        </div>
        <button type="button" className="btn-clay-secondary" onClick={togglePush} disabled={busy === "push"}>
          {busy === "push" ? <Loader2 size={15} className="spin-icon" /> : <BellRing size={15} />}
          <span>{pushEnabled ? uiStrings.disablePush : uiStrings.enablePush}</span>
        </button>
      </header>

      <section className="clay-card reminder-card">
        <div className="card-header-row">
          <div className="card-title-group"><Bell size={19} color="var(--terracotta)" /><h3>{uiStrings.notificationCenter}</h3></div>
          <span className="mint-pill">{unreadCount} {uiStrings.unread}</span>
        </div>
        <div className="reminder-toolbar">
          <label>
            <span className="field-label">{uiStrings.categoryLabel}</span>
            <select className="reminder-category-select" value={filterCategory} onChange={(e) => setFilterCategory(e.target.value)}>
              <option value="all">{uiStrings.allNotifications}</option>
              <option value="medicine">{uiStrings.medicine}</option>
              <option value="appointment">{uiStrings.appointments}</option>
              <option value="medical_test">{uiStrings.medicalTests}</option>
              <option value="follow_up">{uiStrings.followUps}</option>
              <option value="analysis">{uiStrings.analysis}</option>
            </select>
          </label>
          <button type="button" className="btn-clay-secondary" onClick={readAll} disabled={!unreadCount}>
            <Check size={14} /><span>{uiStrings.markAllRead}</span>
          </button>
        </div>
        {notifications.length ? (
          <div className="reminder-notification-list">
            {notifications.map((item) => (
              <article key={item.id} className={`reminder-notification ${item.read_at ? "" : "is-unread"}`}>
                <button type="button" className="reminder-notification-open" onClick={() => handleNotificationClick(item)}>
                  <strong>{item.category === "analysis" ? uiStrings.analysisNotificationTitle : item.title}</strong>
                  <span>{item.category === "analysis" ? uiStrings.analysisNotificationBody : item.body}</span>
                  <small>{categoryLabel(item.category, uiStrings)} · {new Date(item.created_at).toLocaleString(languageCode || undefined)}</small>
                </button>
                <button type="button" className="reminder-icon-action" onClick={() => removeNotification(item.id)} aria-label={uiStrings.deleteNotification || "Delete notification"} title={uiStrings.deleteNotification || "Delete notification"}>
                  <Trash2 size={15} />
                </button>
              </article>
            ))}
          </div>
        ) : <EmptyStatus>{uiStrings.noNotifications}</EmptyStatus>}
      </section>

      <section className="clay-card reminder-card">
        <div className="card-header-row">
          <div className="card-title-group"><Clock3 size={19} color="var(--emerald)" /><h3>{uiStrings.yourReminders}</h3></div>
          <span className="mint-pill">{reminders.filter((item) => item.enabled).length} {uiStrings.active}</span>
        </div>
        {reminders.length ? (
          <div className="reminder-list">
            {reminders.map((item) => (
              <article id={`reminder-${item.id}`} key={item.id} className={`reminder-item ${item.enabled ? "" : "is-disabled"}`}>
                <div className="reminder-item-main">
                  <span className="reminder-category">{categoryLabel(item.category, uiStrings)}</span>
                  <strong>{item.title}</strong>
                  <span>{item.details?.dosage || item.details?.location || item.details?.notes || ""}</span>
                  <small>
                    {item.next_at ? new Date(item.next_at).toLocaleString(languageCode || undefined) : uiStrings.completed}
                    {item.repeat !== "once" ? ` · ${item.repeat}` : ""}
                  </small>
                </div>
                <div className="reminder-item-actions">
                  <button type="button" className="btn-clay-secondary" onClick={() => toggleReminder(item)} disabled={busy === item.id}>
                    {item.enabled ? uiStrings.pause : uiStrings.resume}
                  </button>
                  <button type="button" className="reminder-icon-action" onClick={() => removeReminder(item.id)} aria-label="Delete reminder">
                    <Trash2 size={15} />
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : <EmptyStatus>{uiStrings.noReminders}</EmptyStatus>}
      </section>

      {analysis?.medicines?.length > 0 && (
        <section className="clay-card reminder-card">
          <div className="card-header-row">
            <div className="card-title-group"><FileText size={19} color="var(--terracotta)" /><h3>{uiStrings.prescriptionReview}</h3></div>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
              <span className="mint-pill">{uiStrings.verifyBeforeScheduling}</span>
              {analysis.analysis_id && (
                <button
                  type="button"
                  className="btn-clay-primary"
                  onClick={openBulkReminderPreview}
                  disabled={busy === "bulk-medicines"}
                >
                  <CalendarDays size={15} />
                  <span>Create all medicine reminders</span>
                </button>
              )}
            </div>
          </div>
          {bulkPreviewOpen && (
            <div className="reminder-extracted-item" style={{ marginBottom: "1rem" }}>
              <div className="finding-row-head">
                <strong>Preview &amp; edit reminder times before confirming</strong>
                <span className="mint-pill">{bulkDrafts.length} medicine(s)</span>
              </div>
              {bulkDrafts.map((draft, medIdx) => (
                <div key={`bulk-${draft.index}`} style={{ marginTop: "0.75rem", paddingTop: "0.75rem", borderTop: "1px solid var(--border-subtle, rgba(0,0,0,0.08))" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                    <strong>{draft.name}{draft.dosage ? ` (${draft.dosage})` : ""}</strong>
                    <span className="finding-row-meta">
                      {draft.withFood ? `${draft.withFood} food · ` : ""}
                      {draft.asNeeded ? "As needed (SOS)" : `${draft.durationDays} day(s)`}
                      {draft.needsReview ? " · ⚠ schedule not fully read from prescription — please verify time & duration" : ""}
                    </span>
                  </div>
                  <div className="reminder-times-field" style={{ marginTop: "0.5rem" }}>
                    {draft.times.map((t, timeIdx) => (
                      <div className="reminder-time-row" key={`bulk-time-${medIdx}-${timeIdx}`}>
                        <input
                          type="time"
                          value={t}
                          onChange={(e) => updateBulkDraftTime(medIdx, timeIdx, e.target.value)}
                        />
                        <button
                          type="button"
                          className="reminder-icon-action"
                          onClick={() => removeBulkDraftTime(medIdx, timeIdx)}
                          aria-label="Remove time"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}
                    <button type="button" className="filter-pill-btn" onClick={() => addBulkDraftTime(medIdx)}>
                      <Plus size={13} /> {uiStrings.addTime}
                    </button>
                  </div>
                </div>
              ))}
              <label style={{ display: "flex", gap: "0.5rem", alignItems: "flex-start", marginTop: "1rem" }}>
                <input
                  type="checkbox"
                  checked={bulkVerified}
                  onChange={(e) => setBulkVerified(e.target.checked)}
                />
                <span>I have verified every medicine name, time and duration above against the original prescription.</span>
              </label>
              <div style={{ display: "flex", gap: "0.5rem", marginTop: "1rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn-clay-primary"
                  onClick={confirmBulkReminders}
                  disabled={busy === "bulk-medicines" || !bulkVerified}
                >
                  {busy === "bulk-medicines" ? <Loader2 size={15} className="spin-icon" /> : <Check size={15} />}
                  <span>Confirm &amp; Create All Reminders</span>
                </button>
                <button
                  type="button"
                  className="btn-clay-secondary"
                  onClick={() => setBulkPreviewOpen(false)}
                  disabled={busy === "bulk-medicines"}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
          {file && (
            <div className="reminder-source-document">
              <strong>{uiStrings.sourceDocument}: {file.name}</strong>
              {activeImagePreview && (isPdf
                ? <iframe title="Original prescription PDF" src={activeImagePreview} />
                : <img src={activeImagePreview} alt="Original uploaded prescription" />)}
            </div>
          )}
          {!file && (
            <p className="finding-row-meta">{uiStrings.missingOriginalUpload}</p>
          )}
          {analysis.medicines.map((medicine, index) => {
            const value = medicineEdit(index, medicine);
            const medicineBusy = busy === `medicine-${index}`;
            return (
              <article key={`${medicine.name || "handwriting"}-${index}`} className="reminder-extracted-item">
                <div className="finding-row-head">
                  <strong>{medicine.name || medicine.source_text || `Prescription line ${index + 1}`}</strong>
                  <span className={`badge-reliability ${medicine.uncertain ? "is-warn" : "is-good"}`}>
                    {medicine.uncertain ? uiStrings.uncertainVerify : `${uiStrings.visualConfidence}: ${medicine.visual_confidence}`}
                  </span>
                </div>
                <p className="finding-row-meta">
                  {uiStrings.originalExtractedText}: {medicine.source_text || uiStrings.noLegibleText}
                  {medicine.uncertainty_reason ? ` · ${medicine.uncertainty_reason}` : ""}
                </p>
                <div className="reminder-form-grid">
                  <label><span>{uiStrings.medicineName}</span><input value={value.name} onChange={(e) => updateMedicine(index, "name", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.verifiedDosage}</span><input value={value.dosage} onChange={(e) => updateMedicine(index, "dosage", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.documentedFrequency}</span><input value={value.frequency} onChange={(e) => updateMedicine(index, "frequency", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.duration}</span><input value={value.duration} onChange={(e) => updateMedicine(index, "duration", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.foodInstruction}</span><input value={value.foodInstruction} onChange={(e) => updateMedicine(index, "foodInstruction", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.startDate}</span><input type="date" value={value.startDate} onChange={(e) => updateMedicine(index, "startDate", e.target.value, medicine)} /></label>
                  <label><span>{uiStrings.endDate}</span><input type="date" value={value.endDate} onChange={(e) => updateMedicine(index, "endDate", e.target.value, medicine)} /></label>
                  <label>
                    <span>{uiStrings.repeatSchedule}</span>
                    <select value={value.repeat} onChange={(e) => updateMedicine(index, "repeat", e.target.value, medicine)}>
                      <option value="daily">{uiStrings.everyDay}</option>
                      <option value="weekly">{uiStrings.selectedWeekdays}</option>
                      <option value="custom">{uiStrings.customSelectedDays}</option>
                    </select>
                  </label>
                  <div className="reminder-times-field">
                    <span>{uiStrings.exactTimes}</span>
                    {(value.times || [""]).map((time, timeIndex) => (
                      <div className="reminder-time-row" key={`time-${timeIndex}`}>
                        <input type="time" value={time} onChange={(e) => {
                          const nextTimes = [...value.times];
                          nextTimes[timeIndex] = e.target.value;
                          updateMedicine(index, "times", nextTimes, medicine);
                        }} />
                        {value.times.length > 1 && <button type="button" className="reminder-icon-action" onClick={() => updateMedicine(index, "times", value.times.filter((_, idx) => idx !== timeIndex), medicine)} aria-label="Remove time"><Trash2 size={14} /></button>}
                      </div>
                    ))}
                    <button type="button" className="filter-pill-btn" onClick={() => updateMedicine(index, "times", [...value.times, ""], medicine)}><Plus size={13} /> {uiStrings.addTime}</button>
                  </div>
                </div>
                {(value.repeat === "weekly" || value.repeat === "custom") && (
                  <div className="reminder-weekdays">
                    {WEEKDAYS.map(([day, dayIndex]) => (
                      <label key={day}>
                        <input
                          type="checkbox"
                          checked={(selectedDays[index] || []).includes(dayIndex)}
                          onChange={(event) => {
                            const current = selectedDays[index] || [];
                            setSelectedDays((items) => ({
                              ...items,
                              [index]: event.target.checked
                                ? [...current, dayIndex]
                                : current.filter((value) => value !== dayIndex),
                            }));
                          }}
                        />
                        {day}
                      </label>
                    ))}
                  </div>
                )}
                <label className="reminder-confirmation">
                  <input type="checkbox" checked={Boolean(confirmMedicine[index])} onChange={(e) => setConfirmMedicine((items) => ({ ...items, [index]: e.target.checked }))} />
                  {uiStrings.confirmMedicine}
                </label>
                <button type="button" className="btn-clay-primary" disabled={medicineBusy} onClick={() => createMedicineReminder(index, medicine)}>
                  {medicineBusy ? <Loader2 size={15} className="spin-icon" /> : <Bell size={15} />}
                  <span>{uiStrings.confirmCreateMedicine}</span>
                </button>
              </article>
            );
          })}
        </section>
      )}

      {analysis?.follow_up_instructions?.length > 0 && (
        <section className="clay-card reminder-card">
          <div className="card-header-row"><div className="card-title-group"><CalendarDays size={19} color="var(--amber)" /><h3>{uiStrings.followUpFound}</h3></div></div>
          <p className="finding-row-meta">{uiStrings.followUpDirections}</p>
          {analysis.follow_up_instructions.map((item, index) => (
            <article key={`follow-up-${index}`} className="reminder-extracted-item">
              <strong>{item.instruction}</strong>
              <p className="finding-row-meta">
                {uiStrings.writtenDate}: {item.date_text || uiStrings.noExplicitDate}
                {item.source_context ? ` · ${uiStrings.context}: ${item.source_context}` : ""}
                {item.uncertain ? ` · ${uiStrings.verify}: ${item.reason || "unclear visual text"}` : ""}
              </p>
              <label className="reminder-date-time"><span>{uiStrings.confirmedDateTime}</span><input type="datetime-local" value={followUpDates[index]?.scheduledAt || ""} onChange={(e) => setFollowUpDates((dates) => ({ ...dates, [index]: { scheduledAt: e.target.value } }))} /></label>
              <label className="reminder-confirmation"><input type="checkbox" checked={Boolean(followUpConfirm[index])} onChange={(e) => setFollowUpConfirm((items) => ({ ...items, [index]: e.target.checked }))} />{uiStrings.confirmFollowUp}</label>
              <button type="button" className="btn-clay-secondary" disabled={busy === `follow-${index}`} onClick={() => createFollowUpReminder(index, item)}>{uiStrings.saveFollowUp}</button>
            </article>
          ))}
        </section>
      )}

      <section className="clay-card reminder-card">
        <div className="card-header-row"><div className="card-title-group"><Plus size={19} color="var(--emerald)" /><h3>{uiStrings.addAppointmentTest}</h3></div></div>
        <form className="reminder-form" onSubmit={createManualReminder}>
          <label><span>{uiStrings.reminderType}</span><select className="reminder-type-select" value={manualKind} onChange={(e) => setManualKind(e.target.value)}><option value="appointment">{uiStrings.appointment}</option><option value="medical_test">{uiStrings.medicalTest}</option></select></label>
          <div className="reminder-form-grid reminder-manual-form-grid">
            <label><span>{manualKind === "appointment" ? uiStrings.doctorAppointment : uiStrings.testName}</span><input required value={manualForm.title} onChange={(e) => setManualForm((form) => ({ ...form, title: e.target.value }))} /></label>
            <label><span>{manualKind === "appointment" ? uiStrings.clinicHospital : uiStrings.locationOptional}</span><input value={manualForm.location} onChange={(e) => setManualForm((form) => ({ ...form, location: e.target.value }))} /></label>
            <label><span>{uiStrings.dateTime}</span><input required type="datetime-local" min={localDateTimeValue()} value={manualForm.scheduledAt} onChange={(e) => setManualForm((form) => ({ ...form, scheduledAt: e.target.value }))} /></label>
            <label><span>{uiStrings.reminderLeadTime}</span><select value={manualForm.leadMinutes} onChange={(e) => setManualForm((form) => ({ ...form, leadMinutes: e.target.value }))}><option value="0">{uiStrings.atEventTime}</option><option value="15">{uiStrings.minutesBefore}</option><option value="60">{uiStrings.hourBefore}</option><option value="1440">{uiStrings.dayBefore}</option></select></label>
            <label className="reminder-form-wide"><span>{uiStrings.notesInstructions}</span><textarea rows="2" value={manualForm.notes} onChange={(e) => setManualForm((form) => ({ ...form, notes: e.target.value }))} /></label>
          </div>
          <label className="reminder-confirmation"><input type="checkbox" checked={manualConfirmed} onChange={(e) => setManualConfirmed(e.target.checked)} />{uiStrings.confirmAppointment}</label>
          <button type="submit" className="btn-clay-primary" disabled={busy === "manual"}>{busy === "manual" ? <Loader2 size={15} className="spin-icon" /> : <Plus size={15} />}<span>{uiStrings.createReminder}</span></button>
        </form>
      </section>

      {error && <div className="alert-clay-banner" role="alert">{error}</div>}
      {success && <div className="selected-lang-chip" role="status">{success}</div>}
    </div>
  );
}
