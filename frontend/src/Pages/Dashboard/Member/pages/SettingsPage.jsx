import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import {
  Bell,
  Building2,
  Check,
  ChevronDown,
  CircleHelp,
  CreditCard,
  KeyRound,
  LoaderCircle,
  Moon,
  Palette,
  Save,
  Settings2,
  ShieldCheck,
  Sun,
  Upload,
  UserRound,
} from "lucide-react";
import api from "../../../../api/axiosInstance";
import PasswordResetModal from "../../../../Common_Component/PasswordResetModal";
import { useTheme } from "../../../../Common_Component/themeContext";
import {
  applySettingsPreferences,
  getSettingsPreferences,
  saveSettingsPreferences,
} from "../settingsPreferences";
import "./SettingsPage.css";

const NOTIFICATION_OPTIONS = [
  ["account_verification_updates", "Account verification", "Verification requests and decisions"],
  ["important_announcements", "Important announcements", "Sangha and service announcements"],
];

const SETTINGS_SECTIONS = [
  ["profile", "Profile", UserRound],
  ["security", "Security", KeyRound],
  ["notifications", "Notifications", Bell],
  ["appearance", "Appearance", Palette],
  ["financial", "Financial details", CreditCard],
  ["sangha", "Sangha", Building2],
  ["account", "Account", ShieldCheck],
];

const errorMessage = (error) =>
  error?.response?.data?.detail || error?.message || "Something went wrong. Please try again.";

function readStoredUser() {
  try {
    return JSON.parse(localStorage.getItem("user") || "{}");
  } catch {
    return {};
  }
}

function Toggle({ checked, onChange, disabled = false, label }) {
  return (
    <button
      type="button"
      className={`settings-toggle${checked ? " is-on" : ""}`}
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
    >
      <span />
    </button>
  );
}

function SettingRow({ title, description, checked, onChange, disabled = false }) {
  return (
    <div className={`settings-row${disabled ? " is-disabled" : ""}`}>
      <div>
        <strong>{title}</strong>
        <p>{description}</p>
      </div>
      <Toggle
        checked={checked}
        onChange={onChange}
        disabled={disabled}
        label={title}
      />
    </div>
  );
}

function SettingsSection({ id, icon: Icon, title, description, hidden, children }) {
  return (
    <section
      className="settings-card"
      id={id}
      aria-labelledby={`${id}-title`}
      role="tabpanel"
      tabIndex={0}
      hidden={hidden}
    >
      <div className="settings-card__heading">
        <span className="settings-card__icon"><Icon size={19} /></span>
        <div>
          <h2 id={`${id}-title`}>{title}</h2>
          <p>{description}</p>
        </div>
      </div>
      <div className="settings-card__body">{children}</div>
    </section>
  );
}

export default function SettingsPage({ onLogout, onProfileUpdated, user }) {
  const { theme, setTheme } = useTheme();
  const [storedUser, setStoredUser] = useState(() => user || readStoredUser());
  const role = String(storedUser.role || "member").toLowerCase();
  const canManageSanghas = role === "admin" || role === "superadmin";
  const [activeSection, setActiveSection] = useState("profile");
  const [profile, setProfile] = useState(null);
  const [profileLoading, setProfileLoading] = useState(true);
  const [accountStatus, setAccountStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [profileError, setProfileError] = useState("");
  const [statusError, setStatusError] = useState("");
  const [profileName, setProfileName] = useState("");
  const [profileSaving, setProfileSaving] = useState(false);
  const [photo, setPhoto] = useState("");
  const [photoSaving, setPhotoSaving] = useState(false);
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordResetOpen, setPasswordResetOpen] = useState(false);
  const [preferences, setPreferences] = useState(null);
  const [preferencesSaving, setPreferencesSaving] = useState(false);
  const [preferencesError, setPreferencesError] = useState("");
  const [sanghas, setSanghas] = useState([]);
  const [sanghasLoading, setSanghasLoading] = useState(true);
  const [selectedSanghaId, setSelectedSanghaId] = useState("");
  const [selectedSangha, setSelectedSangha] = useState(null);
  const [sanghaDraft, setSanghaDraft] = useState(null);
  const [sanghaDetailsLoading, setSanghaDetailsLoading] = useState(false);
  const [sanghaError, setSanghaError] = useState("");
  const [sanghaMessage, setSanghaMessage] = useState("");
  const [sanghaSaving, setSanghaSaving] = useState(false);
  const [formMessage, setFormMessage] = useState("");
  const [formError, setFormError] = useState("");
  const [appearance, setAppearance] = useState(getSettingsPreferences);
  const [appearanceMessage, setAppearanceMessage] = useState("");

  const displayName = useMemo(
    () => profile?.profile?.fullname || storedUser.fullname || "Your account",
    [profile, storedUser.fullname],
  );

  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    let active = true;
    const fetchProfile = async () => {
      try {
        const response = await api.get("/me/profile-wizard");
        if (!active) return;
        setProfile(response.data);
        setProfileName(response.data?.profile?.fullname || "");
      } catch (error) {
        if (active) setProfileError(errorMessage(error));
      } finally {
        if (active) setProfileLoading(false);
      }
    };
    const fetchStatus = async () => {
      try {
        const response = await api.get("/me/account-status");
        if (active) setAccountStatus(response.data);
      } catch (error) {
        if (active) setStatusError(errorMessage(error));
      } finally {
        if (active) setStatusLoading(false);
      }
    };
    const fetchPreferences = async () => {
      try {
        const response = await api.get("/me/settings/notification-preferences");
        if (active) setPreferences({ ...response.data, email_notifications: false });
      } catch (error) {
        if (active) setPreferencesError(errorMessage(error));
      }
    };
    const fetchSanghas = async () => {
      try {
        const response = await api.get("/me/settings/sanghas");
        if (!active) return;
        setSanghas(response.data || []);
      } catch (error) {
        if (active) setSanghaError(errorMessage(error));
      } finally {
        if (active) setSanghasLoading(false);
      }
    };
    const fetchPhoto = async () => {
      try {
        const response = await api.get("/me/photo", { responseType: "blob" });
        if (active) setPhoto(URL.createObjectURL(response.data));
      } catch (error) {
        if (active && error.response?.status !== 404) {
          setProfileError((current) => current || errorMessage(error));
        }
      }
    };

    fetchProfile();
    fetchStatus();
    fetchPreferences();
    fetchSanghas();
    fetchPhoto();
    applySettingsPreferences();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!canManageSanghas || !selectedSanghaId) {
      setSelectedSangha(null);
      setSanghaDraft(null);
      setSanghaDetailsLoading(false);
      return undefined;
    }

    let active = true;
    setSelectedSangha(null);
    setSanghaDraft(null);
    setSanghaDetailsLoading(true);
    api.get(`/admin/sanghas/${selectedSanghaId}/details`)
      .then((response) => {
        if (!active) return;
        const sangha = response.data?.sangha;
        if (!sangha || String(sangha.id) !== selectedSanghaId) {
          throw new Error("Sangha details could not be loaded.");
        }
        setSelectedSangha(sangha);
        setSanghaDraft({
          name: sangha.name || "",
          address: sangha.address || "",
          city: sangha.city || "",
          state: sangha.state || "",
        });
      })
      .catch((error) => {
        if (active) setSanghaError(errorMessage(error));
      })
      .finally(() => {
        if (active) setSanghaDetailsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [canManageSanghas, selectedSanghaId]);

  useEffect(() => () => {
    if (photo) URL.revokeObjectURL(photo);
  }, [photo]);

  const saveProfile = async (event) => {
    event.preventDefault();
    setFormMessage("");
    setFormError("");
    setProfileSaving(true);
    try {
      const response = await api.patch("/me/settings/profile", { fullname: profileName });
      setProfile((current) => ({
        ...current,
        profile: { ...current?.profile, fullname: response.data.fullname },
      }));
      const nextUser = { ...storedUser, fullname: response.data.fullname };
      try {
        localStorage.setItem("user", JSON.stringify(nextUser));
      } catch (error) {
        console.error("Unable to persist the updated profile name locally:", error);
      }
      setStoredUser(nextUser);
      onProfileUpdated?.(nextUser);
      setFormMessage("Your name was updated.");
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setProfileSaving(false);
    }
  };

  const uploadPhoto = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setFormMessage("");
    setFormError("");
    setPhotoSaving(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      await api.post("/me/photo", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      const response = await api.get("/me/photo", { responseType: "blob" });
      setPhoto(URL.createObjectURL(response.data));
      setFormMessage("Your profile photo was updated.");
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setPhotoSaving(false);
      event.target.value = "";
    }
  };

  const changePassword = async (event) => {
    event.preventDefault();
    setFormMessage("");
    setFormError("");
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setFormError("New password and confirmation do not match.");
      return;
    }
    setPasswordSaving(true);
    try {
      await api.post("/me/settings/change-password", passwordForm);
      setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
      setFormMessage("Your password was changed.");
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setPasswordSaving(false);
    }
  };

  const updateAppearance = (field, value) => {
    if (field === "theme") {
      setTheme(value);
      setAppearanceMessage(`${value === "dark" ? "Dark" : "Light"} theme applied and saved.`);
      return;
    }
    const next = { ...appearance, [field]: value };
    setAppearance(next);
    applySettingsPreferences(next);
  };

  const openPasswordReset = () => {
    setFormError("");
    setPasswordResetOpen(true);
  };

  const saveNotifications = async () => {
    setPreferencesError("");
    setFormMessage("");
    setPreferencesSaving(true);
    try {
      const response = await api.put("/me/settings/notification-preferences", {
        ...preferences,
        email_notifications: false,
      });
      setPreferences(response.data);
      setFormMessage("Notification preferences were saved.");
    } catch (error) {
      setPreferencesError(errorMessage(error));
    } finally {
      setPreferencesSaving(false);
    }
  };

  const selectSangha = (event) => {
    setSelectedSanghaId(event.target.value);
    setSelectedSangha(null);
    setSanghaDraft(null);
    setSanghaDetailsLoading(Boolean(event.target.value));
    setSanghaError("");
    setSanghaMessage("");
  };

  const saveSangha = async (event) => {
    event.preventDefault();
    if (!selectedSangha || !sanghaDraft) return;

    setSanghaError("");
    setSanghaMessage("");
    const fields = ["name", "address", "city", "state"];
    const changed = Object.fromEntries(
      fields
        .filter((field) => sanghaDraft[field] !== (selectedSangha[field] || ""))
        .map((field) => [field, sanghaDraft[field]]),
    );
    if (!Object.keys(changed).length) {
      setSanghaMessage("Sangha details are already up to date.");
      return;
    }

    setSanghaSaving(true);
    try {
      const response = await api.patch(`/sanghas/${selectedSangha.id}`, changed);
      const updated = { ...selectedSangha, ...response.data };
      setSelectedSangha(updated);
      setSanghaDraft({
        name: updated.name || "",
        address: updated.address || "",
        city: updated.city || "",
        state: updated.state || "",
      });
      setSanghas((current) => current.map((item) =>
        item.id === selectedSangha.id ? { ...item, name: updated.name } : item,
      ));
      setSanghaMessage("Sangha details were saved.");
    } catch (error) {
      setSanghaError(errorMessage(error));
    } finally {
      setSanghaSaving(false);
    }
  };

  const saveAppearance = (event) => {
    event.preventDefault();
    try {
      const saved = saveSettingsPreferences(appearance);
      setAppearance(saved);
      setAppearanceMessage("Appearance preferences are saved on this device.");
    } catch (error) {
      setAppearanceMessage(errorMessage(error));
    }
  };

  const statusLabel = accountStatus
    ? accountStatus.isActive === false
      ? "Inactive"
      : accountStatus.isVerified
        ? "Verified"
        : accountStatus.verificationRequested
          ? "Verification pending"
          : "Not verified"
    : "Unavailable";

  const handleSectionKeyDown = (event) => {
    const currentIndex = SETTINGS_SECTIONS.findIndex(([id]) => id === activeSection);
    let nextIndex;
    switch (event.key) {
      case "ArrowRight":
        nextIndex = (currentIndex + 1) % SETTINGS_SECTIONS.length;
        break;
      case "ArrowLeft":
        nextIndex = (currentIndex - 1 + SETTINGS_SECTIONS.length) % SETTINGS_SECTIONS.length;
        break;
      case "Home":
        nextIndex = 0;
        break;
      case "End":
        nextIndex = SETTINGS_SECTIONS.length - 1;
        break;
      default:
        return;
    }

    event.preventDefault();
    const nextId = SETTINGS_SECTIONS[nextIndex][0];
    setActiveSection(nextId);
    document.getElementById(`settings-tab-${nextId}`)?.focus();
  };

  return (
    <div className={`settings-page settings-page--${role}`}>
      <header className="settings-page__header">
        <div className="settings-page__intro">
          <span className="settings-page__icon" aria-hidden="true">
            <Settings2 size={19} />
          </span>
          <div>
            <h1>Settings</h1>
            <p>Manage your profile, security, and Sangha preferences.</p>
          </div>
        </div>
        <div className="settings-page__meta">
          <span className="settings-role">
            <ShieldCheck size={15} />
            {role.replace(/^./, (letter) => letter.toUpperCase())} account
          </span>
        </div>
      </header>

      {(formMessage || formError) && (
        <div className={`settings-feedback ${formError ? "is-error" : "is-success"}`} role="status">
          {formError ? <CircleHelp size={17} /> : <Check size={17} />}
          <span>{formError || formMessage}</span>
        </div>
      )}

      <div className="settings-layout">
        <nav
          className="settings-nav"
          role="tablist"
          aria-label="Settings sections"
          aria-orientation="horizontal"
          onKeyDown={handleSectionKeyDown}
        >
          {SETTINGS_SECTIONS.map(([id, label, Icon]) => (
            <button
              key={id}
              id={`settings-tab-${id}`}
              className={`settings-nav__item${activeSection === id ? " is-active" : ""}`}
              type="button"
              role="tab"
              aria-selected={activeSection === id}
              aria-controls={`settings-${id}`}
              tabIndex={activeSection === id ? 0 : -1}
              onClick={() => setActiveSection(id)}
            >
              <Icon size={17} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="settings-content">
          <SettingsSection
            id="settings-profile"
            icon={UserRound}
            title="Profile"
            description="Update your display name and profile photo."
            hidden={activeSection !== "profile"}
          >
            {profileError && <p className="settings-inline-error" role="alert">{profileError}</p>}
            <div className="settings-profile">
              <div className="settings-avatar" aria-label={`${displayName} profile photo`}>
                {photo || profile?.profile?.google_picture_url || storedUser.google_picture_url ? (
                  <img
                    src={photo || profile?.profile?.google_picture_url || storedUser.google_picture_url}
                    alt=""
                    referrerPolicy="no-referrer"
                  />
                ) : displayName.slice(0, 1).toUpperCase()}
              </div>
              <div>
                <strong>{displayName}</strong>
                <p>JPG, PNG, or WEBP. Maximum file size: 5 MB.</p>
                <label className="settings-button settings-button--quiet">
                  {photoSaving ? <LoaderCircle className="settings-spin" size={16} /> : <Upload size={16} />}
                  {photoSaving ? "Uploading…" : "Change photo"}
                  <input type="file" accept="image/jpeg,image/png,image/webp" onChange={uploadPhoto} disabled={photoSaving} />
                </label>
              </div>
            </div>
            <form className="settings-form settings-profile-form" onSubmit={saveProfile}>
              <label>
                Full name
                <input value={profileName} onChange={(event) => setProfileName(event.target.value)} maxLength={50} required disabled={profileLoading} />
              </label>
              <label>
                Email
                <input value={profile?.profile?.email || storedUser.email || ""} readOnly />
                <small>Email changes require a verification workflow that is not configured.</small>
              </label>
              <label>
                Phone
                <input value={profile?.profile?.phone || storedUser.phone || ""} readOnly />
                <small>Phone changes are unavailable until verification is supported.</small>
              </label>
              <div className="settings-form__actions">
                <button className="settings-button" type="submit" disabled={profileSaving || profileLoading || !profileName.trim()}>
                  {profileSaving ? <LoaderCircle className="settings-spin" size={16} /> : <Save size={16} />}
                  Save profile
                </button>
              </div>
            </form>
          </SettingsSection>

          <SettingsSection
            id="settings-security"
            icon={KeyRound}
            title="Security"
            description="Manage your password and account security."
            hidden={activeSection !== "security"}
          >
            <form className="settings-form settings-password-form" onSubmit={changePassword}>
              <label>
                Current password
                <input type="password" autoComplete="current-password" value={passwordForm.current_password} onChange={(event) => setPasswordForm({ ...passwordForm, current_password: event.target.value })} required />
              </label>
              <label>
                New password
                <input type="password" autoComplete="new-password" value={passwordForm.new_password} onChange={(event) => setPasswordForm({ ...passwordForm, new_password: event.target.value })} minLength={8} maxLength={128} required />
                <small>At least 8 characters, including a lowercase letter, a number, and a special character.</small>
              </label>
              <label>
                Confirm new password
                <input type="password" autoComplete="new-password" value={passwordForm.confirm_password} onChange={(event) => setPasswordForm({ ...passwordForm, confirm_password: event.target.value })} minLength={8} maxLength={128} required />
              </label>
              <div className="settings-security-actions">
                <button className="settings-button" type="submit" disabled={passwordSaving}>
                  {passwordSaving ? <LoaderCircle className="settings-spin" size={16} /> : <Save size={16} />}
                  {passwordSaving ? "Updating password…" : "Change password"}
                </button>
                <button className="settings-forgot-password" type="button" onClick={openPasswordReset} disabled={profileLoading && !storedUser.phone}>
                  Forgot password?
                </button>
              </div>
            </form>
            <div className="settings-note">
              <ShieldCheck size={18} />
              <p>Password reset uses a two-minute development OTP alert for the registered phone; no SMS is sent. Signing out other devices is unavailable because this app does not track revocable sessions.</p>
            </div>
          </SettingsSection>

          <SettingsSection
            id="settings-notifications"
            icon={Bell}
            title="Notifications"
            description="Choose which in-app updates appear in your notifications."
            hidden={activeSection !== "notifications"}
          >
            {preferencesError && <p className="settings-inline-error" role="alert">{preferencesError}</p>}
            {preferences ? (
              <>
                <SettingRow
                  title="In-app notifications"
                  description="Show notifications in your account."
                  checked={preferences.in_app_notifications}
                  onChange={(value) => setPreferences({ ...preferences, in_app_notifications: value })}
                />
                {NOTIFICATION_OPTIONS.map(([key, title, description]) => (
                  <SettingRow
                    key={key}
                    title={title}
                    description={description}
                    checked={preferences[key]}
                    onChange={(value) => setPreferences({ ...preferences, [key]: value })}
                  />
                ))}
                <SettingRow
                  title="Email notifications"
                  description="Email delivery is not configured for this application."
                  checked={false}
                  onChange={() => {}}
                  disabled
                />
                <div className="settings-form__actions">
                  <button className="settings-button" type="button" onClick={saveNotifications} disabled={preferencesSaving}>
                    {preferencesSaving ? <LoaderCircle className="settings-spin" size={16} /> : <Save size={16} />}
                    Save notification preferences
                  </button>
                </div>
              </>
            ) : (
              <p className="settings-muted">{preferencesError ? "Notification preferences could not be loaded." : "Loading preferences…"}</p>
            )}
          </SettingsSection>

          <SettingsSection
            id="settings-appearance"
            icon={Palette}
            title="Appearance"
            description="Choose how the application is displayed on this device."
            hidden={activeSection !== "appearance"}
          >
            <form className="settings-form" onSubmit={saveAppearance}>
              <label>
                Color theme
                <span className="settings-select-wrap">
                  <select value={theme} onChange={(event) => updateAppearance("theme", event.target.value)}>
                    <option value="light">Light</option>
                    <option value="dark">Dark</option>
                  </select>
                  {theme === "dark" ? <Moon size={16} /> : <Sun size={16} />}
                </span>
              </label>
              <label>
                Display density
                <select value={appearance.density} onChange={(event) => updateAppearance("density", event.target.value)}>
                  <option value="comfortable">Comfortable</option>
                  <option value="compact">Compact</option>
                </select>
              </label>
              <label>
                Date format
                <select value={appearance.dateFormat} onChange={(event) => updateAppearance("dateFormat", event.target.value)}>
                  <option value="DD/MM/YYYY">DD/MM/YYYY</option>
                  <option value="MM/DD/YYYY">MM/DD/YYYY</option>
                  <option value="YYYY-MM-DD">YYYY-MM-DD</option>
                  <option value="DD MMM YYYY">DD MMM YYYY</option>
                </select>
              </label>
              {appearanceMessage && <p className="settings-inline-success" role="status">{appearanceMessage}</p>}
              <div className="settings-form__actions">
                <button className="settings-button" type="submit"><Save size={16} />Save appearance</button>
              </div>
            </form>
          </SettingsSection>

          <SettingsSection
            id="settings-financial"
            icon={CreditCard}
            title="Financial details"
            description="Review the saved bank information associated with your profile."
            hidden={activeSection !== "financial"}
          >
            <div className="settings-data-grid">
              <div><span>Account holder</span><strong>{profileLoading ? "Loading…" : profile?.banking?.account_holder_name || "Not provided"}</strong></div>
              <div><span>Bank</span><strong>{profileLoading ? "Loading…" : profile?.banking?.bank_name || "Not provided"}</strong></div>
              <div><span>Account number</span><strong>{profileLoading ? "Loading…" : profile?.banking?.account_number_masked || "Not provided"}</strong></div>
              <div><span>IFSC</span><strong>{profileLoading ? "Loading…" : profile?.banking?.ifsc_code || "Not provided"}</strong></div>
              <div><span>Account type</span><strong>{profileLoading ? "Loading…" : profile?.banking?.account_type || "Not provided"}</strong></div>
              <div><span>Branch</span><strong>{profileLoading ? "Loading…" : profile?.banking?.branch_name || "Not provided"}</strong></div>
            </div>
            <p className="settings-note settings-note--plain">
              Bank details are read-only here and account numbers remain masked. No UPI or payment-method field is stored in the current account model.
            </p>
          </SettingsSection>

          <SettingsSection
            id="settings-sangha"
            icon={Building2}
            title="Sangha Details"
            description={canManageSanghas
              ? "Select and update a Sangha you are permitted to manage."
              : role === "member" ? "Your assigned Sangha details." : "Review your assigned Sangha details."}
            hidden={activeSection !== "sangha"}
          >
            {sanghaError && <p className="settings-inline-error" role="alert">{sanghaError}</p>}
            {sanghaMessage && <p className="settings-inline-success" role="status">{sanghaMessage}</p>}
            {canManageSanghas ? (
              <>
                <label className="settings-sangha-selector">
                  Select Sangha
                  <select
                    value={selectedSanghaId}
                    onChange={selectSangha}
                    disabled={sanghasLoading || !sanghas.length || sanghaSaving}
                  >
                    <option value="">Select a Sangha</option>
                    {sanghas.map((sangha) => (
                      <option key={sangha.id} value={sangha.id}>{sangha.name}</option>
                    ))}
                  </select>
                </label>
                {sanghasLoading ? (
                  <p className="settings-muted" role="status">Loading Sanghas…</p>
                ) : !sanghas.length ? (
                  <p className="settings-muted">
                    {sanghaError ? "Sangha information could not be loaded." : "No Sanghas are assigned to your account."}
                  </p>
                ) : selectedSanghaId && sanghaDetailsLoading ? (
                  <p className="settings-muted settings-sangha-loading" role="status">
                    <LoaderCircle className="settings-spin" size={16} />
                    Loading Sangha details…
                  </p>
                ) : selectedSangha && sanghaDraft ? (
                  <form className="settings-form settings-sangha-form" onSubmit={saveSangha}>
                    {[
                      ["name", "Sangha Name", 50],
                      ["address", "Address", 255],
                      ["city", "City", 20],
                      ["state", "State", 20],
                    ].map(([field, label, maxLength]) => (
                      <label key={field}>
                        {label}
                        <input
                          required
                          value={sanghaDraft[field]}
                          onChange={(event) => setSanghaDraft((current) => ({
                            ...current,
                            [field]: event.target.value,
                          }))}
                          maxLength={maxLength}
                          disabled={sanghaSaving}
                        />
                      </label>
                    ))}
                    <div className="settings-form__actions">
                      <button className="settings-button" type="submit" disabled={sanghaSaving}>
                        {sanghaSaving ? <LoaderCircle className="settings-spin" size={16} /> : <Save size={16} />}
                        Save Sangha Details
                      </button>
                    </div>
                  </form>
                ) : selectedSanghaId && !sanghaError ? (
                  <p className="settings-muted">Select a Sangha to view its details.</p>
                ) : !selectedSanghaId ? (
                  <p className="settings-muted">Choose a Sangha to view or edit its details.</p>
                ) : null}
              </>
            ) : sanghas.length ? sanghas.map((sangha) => (
              <div className="settings-sangha" key={sangha.id}>
                <div className="settings-sangha__title">
                  <div><strong>{sangha.name}</strong><span>Code: {sangha.code || "—"}</span></div>
                  <span>{sangha.membersCount ?? 0} members</span>
                </div>
                <div className="settings-data-grid">
                  <div><span>Address</span><strong>{sangha.address || "Not provided"}</strong></div>
                  <div><span>City</span><strong>{sangha.city || "Not provided"}</strong></div>
                  <div><span>State</span><strong>{sangha.state || "Not provided"}</strong></div>
                </div>
              </div>
            )) : sanghasLoading ? (
              <p className="settings-muted">Loading Sangha details…</p>
            ) : (
              <p className="settings-muted">
                {sanghaError ? "Sangha information could not be loaded." : role === "member" ? "No Sangha is currently assigned to your account." : "No Sanghas are assigned to your account."}
              </p>
            )}
          </SettingsSection>

          <SettingsSection
            id="settings-account"
            icon={ShieldCheck}
            title="Account"
            description="Review current account status and available account controls."
            hidden={activeSection !== "account"}
          >
            {statusError && <p className="settings-inline-error" role="alert">{statusError}</p>}
            <div className="settings-data-grid">
              <div><span>Account status</span><strong className={accountStatus?.isActive === false ? "settings-status is-inactive" : "settings-status"}>{statusLoading ? "Loading…" : statusLabel}</strong></div>
              <div><span>Profile</span><strong>{statusLoading ? "Loading…" : accountStatus ? (accountStatus.profileComplete ? "Complete" : "Incomplete") : "Unavailable"}</strong></div>
              <div><span>Banking setup</span><strong>{statusLoading ? "Loading…" : accountStatus ? (accountStatus.bankingAdded ? "Complete" : "Incomplete") : "Unavailable"}</strong></div>
              <div><span>Member since</span><strong>Not tracked by the current account record</strong></div>
            </div>
            <div className="settings-note">
              <CircleHelp size={18} />
              <p>Account export, deactivation, and deletion require self-service workflows that are not available. Contact your Sangha administrator for account support.</p>
            </div>
            {onLogout && (
              <button className="settings-button settings-button--quiet" type="button" onClick={onLogout}>
                Sign out
              </button>
            )}
          </SettingsSection>

          <p className="settings-footnote">
            Preferences and contact information are handled according to the existing account and verification workflows.
            <ChevronDown size={14} aria-hidden="true" />
          </p>
        </div>
      </div>
      {passwordResetOpen && (
        <PasswordResetModal
          initialPhone={profile?.profile?.phone || storedUser.phone || ""}
          onClose={() => setPasswordResetOpen(false)}
        />
      )}
    </div>
  );
}
