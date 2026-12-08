import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Download,
  Pencil,
  Search,
  X,
} from "lucide-react";
import {
  downloadResolutionReport,
  fetchReportMembers,
  fetchReportSanghas,
  fetchResolutionRecords,
  updateResolutionRecord,
} from "../api/sanghaReportApi";
import "./SanghaReportModal.css";

const AMOUNT_FIELDS = [
  "savings_amount",
  "sangha_loan",
  "service_charges",
  "loan_repayment",
  "sangha_expenses",
  "other_income",
  "loan_approval_distribution",
];

function formatCreatedAt(value) {
  if (!value) return "—";
  const [datePart, timePart = ""] = String(value).split(/[T ]/, 2);
  const [year, month, day] = datePart.split("-");
  if (!year || !month || !day) return String(value);
  const [hours = "00", minutes = "00"] = timePart.split(":");
  return `${day}-${month}-${year} ${hours}:${minutes}`;
}

const COLUMNS = [
  { key: "created_at", label: "Created At" },
  { key: "member_name", label: "Member" },
  { key: "savings_amount", label: "Savings Amount", editable: true, amount: true },
  { key: "sangha_loan", label: "Sangha Loan", editable: true, amount: true },
  { key: "service_charges", label: "Service Charges", editable: true, amount: true },
  { key: "loan_repayment", label: "Loan Repayment", editable: true, amount: true },
  { key: "sangha_expenses", label: "Sangha Expenses", editable: true, amount: true },
  { key: "other_income", label: "Other Income", editable: true, amount: true },
  {
    key: "loan_approval_distribution",
    label: "Loan Approval Distribution",
    editable: true,
    amount: true,
  },
  { key: "total_amount_transaction", label: "Total Amount", amount: true },
];

const MAX_AMOUNT_CENTS = 999999999999n;

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

function parseAmountToCents(value) {
  const normalized = String(value ?? "").trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(normalized)) return null;
  const [whole, fraction = ""] = normalized.split(".");
  try {
    return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  } catch {
    return null;
  }
}

function formatCents(cents) {
  const whole = cents / 100n;
  const fraction = String(cents % 100n).padStart(2, "0");
  return `${whole}.${fraction}`;
}

function createDraft(record) {
  return {
    ...Object.fromEntries(
      AMOUNT_FIELDS.map((field) => [field, String(record[field] ?? "")]),
    ),
  };
}

function SanghaReportModal({ onClose }) {
  const [sanghas, setSanghas] = useState([]);
  const [members, setMembers] = useState([]);
  const [sanghaId, setSanghaId] = useState("");
  const [memberId, setMemberId] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState([]);
  const [loadingSanghas, setLoadingSanghas] = useState(true);
  const [loadingMembers, setLoadingMembers] = useState(false);
  const [reportStatus, setReportStatus] = useState("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const reportController = useRef(null);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handleKeyDown = (event) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose]);

  useEffect(() => {
    const controller = new AbortController();
    fetchReportSanghas({ signal: controller.signal })
      .then((response) => {
        if (!Array.isArray(response.data)) {
          throw new Error("The Sangha list response was not a list.");
        }
        setSanghas(response.data);
      })
      .catch((error) => {
        if (error.name !== "CanceledError") {
          setErrorMessage(
            getErrorMessage(error, "Unable to load the Sanghas available to you."),
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingSanghas(false);
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!sanghaId) {
      return undefined;
    }

    const controller = new AbortController();
    fetchReportMembers(sanghaId, { signal: controller.signal })
      .then((response) => {
        if (!Array.isArray(response.data)) {
          throw new Error("The member list response was not a list.");
        }
        setMembers(response.data);
      })
      .catch((error) => {
        if (error.name !== "CanceledError") {
          setErrorMessage(
            getErrorMessage(error, "Unable to load members for the selected Sangha."),
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingMembers(false);
      });

    return () => controller.abort();
  }, [sanghaId]);

  const loadReport = (nextSanghaId, nextMemberId, nextFromDate, nextToDate) => {
    reportController.current?.abort();
    const rangeInvalid =
      nextFromDate && nextToDate && nextFromDate > nextToDate;
    setRows([]);
    setEditingId(null);
    setDraft(null);
    if (
      !nextSanghaId ||
      !nextMemberId ||
      !nextFromDate ||
      !nextToDate ||
      rangeInvalid
    ) {
      setReportStatus("idle");
      if (rangeInvalid) {
        setErrorMessage("From Date must be on or before To Date.");
      } else {
        setErrorMessage("");
      }
      return;
    }

    const controller = new AbortController();
    reportController.current = controller;
    const filters = {
      sangha_id: Number(nextSanghaId),
      from_date: nextFromDate,
      to_date: nextToDate,
    };
    if (nextMemberId !== "all") filters.member_id = Number(nextMemberId);

    setErrorMessage("");
    setReportStatus("loading");
    fetchResolutionRecords(filters, { signal: controller.signal })
      .then((response) => {
        if (!Array.isArray(response.data)) {
          throw new Error("The report response was not a list of records.");
        }
        setRows(response.data);
        setReportStatus("success");
      })
      .catch((error) => {
        if (error.name !== "CanceledError") {
          setErrorMessage(
            getErrorMessage(error, "Unable to load the resolution records."),
          );
          setReportStatus("error");
        }
      });
  };

  useEffect(
    () => () => {
      reportController.current?.abort();
    },
    [],
  );

  const selectedSangha = sanghas.find(
    (sangha) => String(sangha.id) === String(sanghaId),
  );
  const visibleRows = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    if (!needle) return rows;
    return rows.filter((row) =>
      COLUMNS.some((column) =>
        String(
          column.key === "created_at"
            ? formatCreatedAt(row.created_at)
            : row[column.key] ?? "",
        )
          .toLocaleLowerCase()
          .includes(needle),
      ),
    );
  }, [rows, search]);

  const handleSanghaChange = (event) => {
    const nextSanghaId = event.target.value;
    setSanghaId(nextSanghaId);
    setMembers([]);
    setLoadingMembers(Boolean(nextSanghaId));
    setMemberId("");
    setSearch("");
    loadReport(nextSanghaId, "", fromDate, toDate);
  };

  const handleMemberChange = (event) => {
    const nextMemberId = event.target.value;
    setMemberId(nextMemberId);
    loadReport(sanghaId, nextMemberId, fromDate, toDate);
  };

  const handleFromDateChange = (event) => {
    const nextFromDate = event.target.value;
    setFromDate(nextFromDate);
    loadReport(sanghaId, memberId, nextFromDate, toDate);
  };

  const handleToDateChange = (event) => {
    const nextToDate = event.target.value;
    setToDate(nextToDate);
    loadReport(sanghaId, memberId, fromDate, nextToDate);
  };

  const startEditing = (row) => {
    setEditingId(row.id);
    setDraft(createDraft(row));
    setErrorMessage("");
  };

  const cancelEditing = () => {
    setEditingId(null);
    setDraft(null);
    setErrorMessage("");
  };

  const updateDraft = (field, value) => {
    setDraft((current) => ({ ...current, [field]: value }));
  };

  const saveEditing = async () => {
    let totalCents = 0n;
    for (const field of AMOUNT_FIELDS) {
      const cents = parseAmountToCents(draft[field]);
      if (cents === null || cents > MAX_AMOUNT_CENTS) {
        setErrorMessage("Enter valid non-negative amounts with up to two decimals.");
        return;
      }
      totalCents += cents;
    }
    if (totalCents > MAX_AMOUNT_CENTS) {
      setErrorMessage("The total amount exceeds the supported limit.");
      return;
    }

    setSaving(true);
    setErrorMessage("");
    try {
      const response = await updateResolutionRecord(editingId, draft);
      const updatedRow = response.data;
      setRows((currentRows) =>
        currentRows.map((row) => (row.id === editingId ? updatedRow : row)),
      );
      setEditingId(null);
      setDraft(null);
    } catch (error) {
      setErrorMessage(
        getErrorMessage(error, "Unable to save this resolution record."),
      );
    } finally {
      setSaving(false);
    }
  };

  const exportReport = async () => {
    if (!selectedSangha || visibleRows.length === 0) return;
    const filters = {
      sangha_id: Number(sanghaId),
      from_date: fromDate,
      to_date: toDate,
    };
    if (memberId !== "all") filters.member_id = Number(memberId);

    setExporting(true);
    setErrorMessage("");
    try {
      const response = await downloadResolutionReport(filters, search.trim());
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement("a");
      const safeSanghaName = selectedSangha.name
        .replace(/[^A-Za-z0-9._-]+/g, "_")
        .replace(/^_+|_+$/g, "");
      anchor.href = url;
      anchor.download = `Sangha_Report_${safeSanghaName}_${fromDate}_to_${toDate}.xlsx`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setErrorMessage(
        getErrorMessage(error, "Unable to download the Sangha report."),
      );
    } finally {
      setExporting(false);
    }
  };

  const readyForReport =
    Boolean(sanghaId && memberId && fromDate && toDate) && fromDate <= toDate;

  return (
    <div
      className="sr-overlay"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        id="sangha-report-modal"
        className="sr-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sr-modal-title"
      >
        <header className="sr-modal__header">
          <div>
            <h2 id="sr-modal-title">Sangha&apos;s Report</h2>
            <p>Review and export resolution records for a selected Sangha.</p>
          </div>
          <button
            type="button"
            className="sr-icon-button sr-modal__close"
            aria-label="Close Sangha report"
            onClick={onClose}
          >
            <X size={20} />
          </button>
        </header>

        <div className="sr-toolbar">
          <div className="sr-toolbar__group sr-toolbar__group--selection">
            <label className="sr-field">
              <span>Select Sangha</span>
              <select
                value={sanghaId}
                onChange={handleSanghaChange}
                disabled={loadingSanghas || saving}
              >
                <option value="">
                  {loadingSanghas ? "Loading Sanghas..." : "Select Sangha"}
                </option>
                {sanghas.map((sangha) => (
                  <option key={sangha.id} value={sangha.id}>
                    {sangha.name}
                    {sangha.code ? ` (${sangha.code})` : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="sr-field">
              <span>Select Member</span>
              <select
                value={memberId}
                onChange={handleMemberChange}
                disabled={!sanghaId || loadingMembers || saving}
              >
                <option value="">
                  {!sanghaId
                    ? "Select Sangha first"
                    : loadingMembers
                      ? "Loading members..."
                      : "Select Member"}
                </option>
                <option value="all">All</option>
                {members.map((member) => (
                  <option key={member.id} value={member.id}>
                    {member.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="sr-field sr-search">
            <span>Search records</span>
            <div className="sr-search__input-wrap">
              <Search size={17} aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search any column"
                aria-label="Search any report column"
              />
            </div>
          </label>

          <div className="sr-toolbar__group sr-toolbar__group--dates">
            <label className="sr-field">
              <span>From Date</span>
              <input
                type="date"
                value={fromDate}
                disabled={saving}
                onChange={handleFromDateChange}
              />
            </label>
            <label className="sr-field">
              <span>To Date</span>
              <input
                type="date"
                value={toDate}
                min={fromDate || undefined}
                disabled={saving}
                onChange={handleToDateChange}
              />
            </label>
          </div>
        </div>

        {errorMessage && (
          <div className="sr-alert" role="alert">
            {errorMessage}
          </div>
        )}

        <div className="sr-table-scroll" aria-live="polite">
          <table className="sr-table">
            <thead>
              <tr>
                <th scope="col">S.No</th>
                {COLUMNS.map((column) => (
                  <th scope="col" key={column.key}>
                    {column.label}
                  </th>
                ))}
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {reportStatus === "loading" && (
                <tr>
                  <td className="sr-table__state" colSpan={COLUMNS.length + 2}>
                    <span className="sr-spinner" aria-hidden="true" />
                    Loading resolution records...
                  </td>
                </tr>
              )}
              {reportStatus === "idle" && (
                <tr>
                  <td className="sr-table__state" colSpan={COLUMNS.length + 2}>
                    Select a Sangha, member, and date range to view records.
                  </td>
                </tr>
              )}
              {reportStatus === "success" && visibleRows.length === 0 && (
                <tr>
                  <td className="sr-table__state" colSpan={COLUMNS.length + 2}>
                    {rows.length ? "No records match your search." : "No records found"}
                  </td>
                </tr>
              )}
              {reportStatus === "error" && (
                <tr>
                  <td className="sr-table__state" colSpan={COLUMNS.length + 2}>
                    Unable to display the report records.
                  </td>
                </tr>
              )}
              {reportStatus === "success" &&
                visibleRows.map((row, index) => {
                  const isEditing = editingId === row.id;
                  const draftTotalCents = isEditing
                    ? AMOUNT_FIELDS.reduce((sum, field) => {
                        const cents = parseAmountToCents(draft[field]);
                        return cents === null ? null : sum + cents;
                      }, 0n)
                    : null;
                  return (
                    <tr key={row.id}>
                      <td>{index + 1}</td>
                      {COLUMNS.map((column) => (
                        <td key={column.key}>
                          {isEditing && column.editable ? (
                            <input
                              className="sr-cell-input"
                              type={column.amount ? "number" : "date"}
                              min={column.amount ? "0" : undefined}
                              max={column.amount ? "9999999999.99" : undefined}
                              step={column.amount ? "0.01" : undefined}
                              value={draft[column.key]}
                              onChange={(event) =>
                                updateDraft(column.key, event.target.value)
                              }
                              aria-label={`${column.label} for ${row.member_name}`}
                            />
                          ) : isEditing &&
                            column.key === "total_amount_transaction" &&
                            draftTotalCents !== null ? (
                            formatCents(draftTotalCents)
                          ) : column.key === "created_at" ? (
                            formatCreatedAt(row.created_at)
                          ) : (
                            row[column.key] ?? "—"
                          )}
                        </td>
                      ))}
                      <td className="sr-table__actions">
                        {isEditing ? (
                          <>
                            <button
                              type="button"
                              className="sr-icon-button sr-action-button sr-action-button--save"
                              aria-label={`Save changes for ${row.member_name}`}
                              onClick={saveEditing}
                              disabled={saving}
                            >
                              <Check size={17} />
                            </button>
                            <button
                              type="button"
                              className="sr-icon-button sr-action-button sr-action-button--cancel"
                              aria-label={`Cancel changes for ${row.member_name}`}
                              onClick={cancelEditing}
                              disabled={saving}
                            >
                              <X size={17} />
                            </button>
                          </>
                        ) : (
                          <button
                            type="button"
                            className="sr-icon-button sr-action-button"
                            aria-label={`Edit record for ${row.member_name}`}
                            onClick={() => startEditing(row)}
                            disabled={editingId !== null}
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>

        <footer className="sr-modal__footer">
          <span>
            {readyForReport
              ? `${visibleRows.length} ${visibleRows.length === 1 ? "record" : "records"} shown`
              : "Choose filters to load report data"}
          </span>
          <button
            type="button"
            className="sr-download-button"
            onClick={exportReport}
            disabled={!readyForReport || visibleRows.length === 0 || exporting}
          >
            <Download size={17} />
            {exporting ? "Preparing..." : "Download Report"}
          </button>
        </footer>
      </section>
    </div>
  );
}

export default SanghaReportModal;
