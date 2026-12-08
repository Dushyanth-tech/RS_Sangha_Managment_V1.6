import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, EyeOff, LoaderCircle, X, CheckCircle2 } from "lucide-react";
import api from "../api/axiosInstance";
import "./PasswordResetModal.css";

const countdown = (seconds) => `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
const strongPassword = (value) => value.length >= 8 && /[a-z]/.test(value) && /\d/.test(value) && /[!@#$%^&*(),.?":{}|<>_\-+=/\\[\]]/.test(value);
const errorText = (error, fallback) => error?.response?.data?.detail || fallback;

export default function PasswordResetModal({ onClose, initialPhone = "" }) {
  const [stage, setStage] = useState(initialPhone.trim() ? "sending" : "phone");
  const [phone, setPhone] = useState(initialPhone.replace(/\D/g, "").slice(-10));
  const [maskedPhone, setMaskedPhone] = useState("");
  const [digits, setDigits] = useState(Array(6).fill(""));
  const [resetToken, setResetToken] = useState("");
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [resendSeconds, setResendSeconds] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const inputRefs = useRef([]);
  const startedRef = useRef(false);
  const digitsValue = digits.join("");

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event) => { if (event.key === "Escape" && !busy) onClose?.(); };
    window.addEventListener("keydown", onKeyDown);
    return () => { document.body.style.overflow = previous; window.removeEventListener("keydown", onKeyDown); };
  }, [busy, onClose]);

  useEffect(() => {
    if (stage !== "otp" || (secondsLeft <= 0 && resendSeconds <= 0)) return undefined;
    const timer = window.setTimeout(() => {
      setSecondsLeft((value) => Math.max(0, value - 1));
      setResendSeconds((value) => Math.max(0, value - 1));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [stage, secondsLeft, resendSeconds]);

  const sendCode = useCallback(async () => {
    setError("");
    if (!/^\d{10}$/.test(phone)) { setError("Enter a valid 10-digit mobile number."); return; }
    setBusy(true);
    try {
      const response = await api.post("/auth/forgot-password", { phone });
      setMaskedPhone(response.data.masked_phone || "");
      if (response.data.otp) window.alert("Your OTP is: " + response.data.otp);
      setDigits(Array(6).fill("")); setSecondsLeft(300); setResendSeconds(60); setStage("otp");
      window.setTimeout(() => inputRefs.current[0]?.focus(), 0);
    } catch (requestError) {
      setError(errorText(requestError, "Unable to start password recovery right now. Please try again."));
    } finally { setBusy(false); }
  }, [phone]);

  useEffect(() => {
    if (!initialPhone.trim() || startedRef.current) return;
    startedRef.current = true;
    void sendCode();
  }, [initialPhone, sendCode]);

  const changeDigit = (position, value) => {
    const onlyDigits = value.replace(/\D/g, "");
    if (onlyDigits.length > 1) {
      const next = Array(6).fill(""); [...onlyDigits.slice(0, 6)].forEach((digit, index) => { next[index] = digit; });
      setDigits(next); inputRefs.current[Math.min(onlyDigits.length, 5)]?.focus(); return;
    }
    setDigits((current) => current.map((digit, index) => index === position ? onlyDigits : digit));
    if (onlyDigits && position < 5) inputRefs.current[position + 1]?.focus();
  };

  const verifyCode = async (event) => {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const response = await api.post("/auth/verify-reset-otp", { phone, otp: digitsValue });
      setResetToken(response.data.reset_token); setStage("reset");
    } catch (requestError) {
      setError(errorText(requestError, "The code is invalid or expired. Request a new code and try again."));
    } finally { setBusy(false); }
  };

  const resetPassword = async (event) => {
    event.preventDefault(); setError("");
    if (!newPassword || !confirmPassword) { setError("Both password fields are required."); return; }
    if (!strongPassword(newPassword)) { setError("Use at least 8 characters, including a lowercase letter, a number, and a special character."); return; }
    if (newPassword !== confirmPassword) { setError("Passwords do not match."); return; }
    setBusy(true);
    try {
      await api.post("/auth/reset-password", { reset_token: resetToken, new_password: newPassword, confirm_password: confirmPassword });
      setResetToken(""); setStage("success");
    } catch (requestError) {
      setError(errorText(requestError, "Unable to reset the password. Request a new code and try again."));
    } finally { setBusy(false); }
  };

  const expired = secondsLeft <= 0;
  return <div className="password-reset-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) onClose?.(); }}>
    <section className="password-reset-modal" role="dialog" aria-modal="true" aria-labelledby="password-reset-title">
      <button className="password-reset-close" type="button" onClick={onClose} disabled={busy} aria-label="Close password reset"><X size={19} /></button>
      <span className="password-reset-kicker">ACCOUNT SECURITY</span>
      {stage === "sending" && <>
        <h2 id="password-reset-title">Forgot Password?</h2>
        <p className="password-reset-intro">Checking your registered mobile number…</p>
        {busy && <p className="password-reset-status" role="status"><LoaderCircle className="password-reset-spinner" size={16} /> Preparing your verification code…</p>}
        {error && <p className="password-reset-error" role="alert">{error}</p>}
        <div className="password-reset-actions"><button className="password-reset-secondary" type="button" onClick={onClose}>Cancel</button>{error && <button className="password-reset-submit" type="button" onClick={sendCode} disabled={busy}>Try again</button>}</div>
      </>}
      {stage === "phone" && <>
        <h2 id="password-reset-title">Forgot Password?</h2>
        <p className="password-reset-intro">Enter the 10-digit mobile number registered to your RS-Sangha account.</p>
        <form className="password-reset-form" onSubmit={(event) => { event.preventDefault(); setStage("sending"); void sendCode(); }}>
          <label>Registered Mobile Number<input autoComplete="tel-national" type="tel" inputMode="numeric" maxLength={10} pattern="[0-9]{10}" value={phone} onChange={(event) => setPhone(event.target.value.replace(/\D/g, "").slice(0, 10))} required /></label>
          {error && <p className="password-reset-error" role="alert">{error}</p>}
          <div className="password-reset-actions"><button className="password-reset-secondary" type="button" onClick={onClose}>Cancel</button><button className="password-reset-submit" type="submit" disabled={busy}>{busy ? <><LoaderCircle className="password-reset-spinner" size={16} />Checking…</> : "Continue"}</button></div>
        </form>
      </>}
      {stage === "otp" && <>
        <h2 id="password-reset-title">Verify Your Phone Number</h2>
        <p className="password-reset-intro">Enter the six-digit code for the registered mobile {maskedPhone ? `number ending in ${maskedPhone.slice(-4)}` : "number, if an account matches"}.</p>
        <form className="password-reset-form" onSubmit={verifyCode}>
          <div className="password-otp-boxes" aria-label="6-digit verification code">
            {digits.map((digit, index) => <input key={index} ref={(node) => { inputRefs.current[index] = node; }} aria-label={`OTP digit ${index + 1}`} type="text" inputMode="numeric" autoComplete={index === 0 ? "one-time-code" : "off"} maxLength={6} value={digit} onChange={(event) => changeDigit(index, event.target.value)} onKeyDown={(event) => { if (event.key === "Backspace" && !digits[index] && index > 0) inputRefs.current[index - 1]?.focus(); if (event.key === "ArrowLeft" && index > 0) inputRefs.current[index - 1]?.focus(); if (event.key === "ArrowRight" && index < 5) inputRefs.current[index + 1]?.focus(); }} onPaste={(event) => { event.preventDefault(); changeDigit(index, event.clipboardData.getData("text")); }} />)}
          </div>
          <p className={`password-otp-countdown${expired ? " is-expired" : ""}`} aria-live="polite">{expired ? "OTP has expired. Please request a new code." : `OTP expires in ${countdown(secondsLeft)}`}</p>
          {error && <p className="password-reset-error" role="alert">{error}</p>}
          <div className="password-reset-actions"><button className="password-reset-secondary" type="button" onClick={() => { setError(""); setDigits(Array(6).fill("")); setSecondsLeft(0); setResendSeconds(0); setStage("phone"); }} disabled={busy}>Change number</button><button className="password-reset-submit" type="submit" disabled={busy || expired || digitsValue.length !== 6}>{busy ? <><LoaderCircle className="password-reset-spinner" size={16} />Verifying…</> : "Verify code"}</button></div>
          <button className="password-reset-resend" type="button" onClick={() => sendCode()} disabled={busy || (!expired && resendSeconds > 0)}>{busy ? "Please wait…" : resendSeconds > 0 && !expired ? `Resend code in ${countdown(resendSeconds)}` : "Resend code"}</button>
        </form>
      </>}
      {stage === "reset" && <>
        <h2 id="password-reset-title">Reset Your Password</h2>
        <p className="password-reset-intro">Choose a new password for your account.</p>
        <form onSubmit={resetPassword} className="password-reset-form">
          <label>New Password<span className="password-reset-input-wrap"><input type={showPassword ? "text" : "password"} autoComplete="new-password" maxLength={128} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /><button className="password-reset-visibility" type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide new password" : "Show new password"}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></span><small>At least 8 characters, including a lowercase letter, a number, and a special character.</small></label>
          <label>Confirm New Password<span className="password-reset-input-wrap"><input type={showConfirm ? "text" : "password"} autoComplete="new-password" maxLength={128} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required /><button className="password-reset-visibility" type="button" onClick={() => setShowConfirm((value) => !value)} aria-label={showConfirm ? "Hide confirmation" : "Show confirmation"}>{showConfirm ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label>
          {error && <p className="password-reset-error" role="alert">{error}</p>}
          <div className="password-reset-actions"><button className="password-reset-secondary" type="button" onClick={onClose} disabled={busy}>Cancel</button><button className="password-reset-submit" type="submit" disabled={busy}>{busy ? <><LoaderCircle className="password-reset-spinner" size={16} />Saving…</> : "Reset Password"}</button></div>
        </form>
      </>}
      {stage === "success" && <div className="password-reset-success"><CheckCircle2 size={34} /><h2 id="password-reset-title">Password reset complete</h2><p className="password-reset-intro">Your password has been updated. You can now sign in.</p><button className="password-reset-submit" type="button" onClick={onClose}>Back to login</button></div>}
    </section>
  </div>;
}
