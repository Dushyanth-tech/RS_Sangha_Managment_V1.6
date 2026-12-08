import { useMemo, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, Search, Send, X } from "lucide-react";
import api from "../api/axiosInstance";
import "./HelpSupport.css";

const FAQS = [
  {
    id: "register",
    question: "How do I register for an RS-Sangha account?",
    answer:
      "Choose Sign up on the login page and provide your name, username, email address, phone number, and password. New accounts are created with the Member role.",
  },
  {
    id: "password",
    question: "How can I change or reset my password?",
    answer:
      "To change it while signed in, go to Settings > Security and enter your current and new password. If forgotten, choose Forgot Password on the login page, enter your registered 10-digit phone number, then use the six-digit code displayed by the recovery flow to set a new password.",
  },
  {
    id: "profile",
    question: "How do I update my profile information?",
    answer:
      "Open Settings to update your profile name and photo. Email and phone number changes are not currently available in the profile settings.",
  },
  {
    id: "sangha",
    question: "How do I join a Sangha?",
    answer:
      "For members, Sangha membership is assigned by an administrator. If you are not assigned yet, contact your administrator through your usual communication channel. Your Sangha appears in My Sangha after you are added.",
  },
  {
    id: "my-sangha",
    question: "Where can a member see their Sangha and membership details?",
    answer:
      "In the Member Dashboard, open My Sangha to view the Sangha assigned to your account, its details, and the member list available to you.",
  },
  {
    id: "notifications",
    question: "How can I manage my notification preferences?",
    answer:
      "Open Settings and select Notifications to choose which in-app account verification updates and important announcements appear in your notifications.",
  },
  {
    id: "email-phone",
    question: "Can I change my registered email address or phone number?",
    answer:
      "Changing the registered email address or phone number is not currently supported in Settings. Use the Contact Us form below if you need help with your account.",
  },
  {
    id: "contact",
    question: "How do I contact RS-Sangha support?",
    answer:
      "Send your question using the Contact Us form below. Your message is saved and linked to your signed-in account.",
  },
  {
    id: "administrator",
    question: "How do I contact my Sangha administrator?",
    answer:
      "The Member Dashboard shows your Sangha administrator's name, but it does not provide in-app direct messaging. Use your usual communication channel to contact them; use the Contact Us form below for help with RS-Sangha itself.",
  },
];

const EMPTY_FORM = {
  full_name: "",
  email: "",
  subject: "",
  message: "",
};

function getErrorMessage(error) {
  const detail = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item?.msg).filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  return "We couldn't send your message. Please try again.";
}

export default function HelpSupport() {
  const [query, setQuery] = useState("");
  const [openFaq, setOpenFaq] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submissionStatus, setSubmissionStatus] = useState(null);
  const submittingRef = useRef(false);

  const filteredFaqs = useMemo(() => {
    const search = query.trim().toLocaleLowerCase();
    if (!search) return FAQS;
    return FAQS.filter(({ question, answer }) =>
      `${question} ${answer}`.toLocaleLowerCase().includes(search),
    );
  }, [query]);

  const updateForm = (event) => {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
    setSubmissionStatus(null);
  };

  const submitForm = async (event) => {
    event.preventDefault();
    if (submittingRef.current) return;

    const normalizedForm = Object.fromEntries(
      Object.entries(form).map(([key, value]) => [key, value.trim()]),
    );
    if (Object.values(normalizedForm).some((value) => !value)) {
      setSubmissionStatus({
        type: "error",
        message: "Please complete all fields before sending your message.",
      });
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedForm.email)) {
      setSubmissionStatus({
        type: "error",
        message: "Please enter a valid email address.",
      });
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setSubmissionStatus(null);
    try {
      await api.post("/support-requests", normalizedForm);
      setForm(EMPTY_FORM);
      setSubmissionStatus({
        type: "success",
        message: "Your message has been received.",
      });
    } catch (error) {
      setSubmissionStatus({ type: "error", message: getErrorMessage(error) });
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div className="help-page">
      <header className="help-page__header">
        <h1>Help &amp; Support</h1>
        <p>
          We&apos;re here to help. Find answers to your questions below or
          contact us directly.
        </p>
      </header>

      <div className="help-search">
        <Search size={19} aria-hidden="true" />
        <label
          className="help-search__sr-only"
          htmlFor="help-faq-search"
        >
          Search frequently asked questions
        </label>
        <input
          id="help-faq-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search for a question..."
          aria-label="Search for a question"
        />
        {query && (
          <button
            type="button"
            className="help-search__clear"
            aria-label="Clear search"
            onClick={() => setQuery("")}
          >
            <X size={17} aria-hidden="true" />
          </button>
        )}
      </div>

      <section className="help-faq" aria-labelledby="help-faq-title">
        <h2 id="help-faq-title">Frequently Asked Questions</h2>
        {filteredFaqs.length ? (
          <div className="help-faq__list">
            {filteredFaqs.map(({ id, question, answer }) => {
              const isOpen = openFaq === id;
              const questionId = `help-faq-question-${id}`;
              return (
                <article className="help-faq__item" key={id}>
                  <h3>
                    <button
                      id={questionId}
                      type="button"
                      className="help-faq__question"
                      aria-expanded={isOpen}
                      aria-controls={`help-faq-answer-${id}`}
                      onClick={() => setOpenFaq(isOpen ? null : id)}
                    >
                      <span>{question}</span>
                      <ChevronDown
                        size={18}
                        aria-hidden="true"
                        className={isOpen ? "is-open" : ""}
                      />
                    </button>
                  </h3>
                  <div
                    id={`help-faq-answer-${id}`}
                    className={`help-faq__panel ${isOpen ? "is-open" : ""}`}
                    role="region"
                    aria-labelledby={questionId}
                    aria-hidden={!isOpen}
                  >
                    <p>{answer}</p>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <p className="help-faq__empty" role="status">
            No matching questions found.
          </p>
        )}
      </section>

      <section className="help-contact" aria-labelledby="help-contact-title">
        <h2 id="help-contact-title">Still need help?</h2>
        <div className="help-contact__card">
          <h3>Contact Us</h3>
          <form onSubmit={submitForm} noValidate>
            <fieldset disabled={isSubmitting}>
              <div className="help-form__field">
                <label htmlFor="help-full-name">Full Name</label>
                <input
                  id="help-full-name"
                  name="full_name"
                  type="text"
                  autoComplete="name"
                  maxLength={100}
                  value={form.full_name}
                  onChange={updateForm}
                  required
                />
              </div>
              <div className="help-form__field">
                <label htmlFor="help-email">Email Address</label>
                <input
                  id="help-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  maxLength={254}
                  value={form.email}
                  onChange={updateForm}
                  required
                />
              </div>
              <div className="help-form__field">
                <label htmlFor="help-subject">Subject</label>
                <input
                  id="help-subject"
                  name="subject"
                  type="text"
                  maxLength={200}
                  value={form.subject}
                  onChange={updateForm}
                  required
                />
              </div>
              <div className="help-form__field">
                <label htmlFor="help-message">Message</label>
                <textarea
                  id="help-message"
                  name="message"
                  rows={6}
                  maxLength={5000}
                  value={form.message}
                  onChange={updateForm}
                  required
                />
              </div>
            </fieldset>

            {submissionStatus && (
              <p
                className={`help-form__status help-form__status--${submissionStatus.type}`}
                role={submissionStatus.type === "error" ? "alert" : "status"}
              >
                {submissionStatus.type === "success" && (
                  <CheckCircle2 size={17} aria-hidden="true" />
                )}
                {submissionStatus.message}
              </p>
            )}

            <button
              type="submit"
              className="help-form__submit"
              disabled={isSubmitting}
              aria-busy={isSubmitting}
            >
              <Send size={17} aria-hidden="true" />
              <span>{isSubmitting ? "Sending..." : "Send Message"}</span>
            </button>
          </form>
        </div>
      </section>

      <footer className="help-footer">
        <p>
          © {new Date().getFullYear()} RS-Sangha. All Rights Reserved.
          <span>Implemented by Webnine Technology</span>
        </p>
      </footer>
    </div>
  );
}
