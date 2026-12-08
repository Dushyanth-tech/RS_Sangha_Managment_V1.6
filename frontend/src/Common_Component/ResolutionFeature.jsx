import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import api from "../api/axiosInstance";
import "./ResolutionFeature.css";

const AMOUNT_FIELDS = [
  "savings_amount",
  "sangha_loan",
  "service_charges",
  "loan_repayment",
  "sangha_expenses",
  "other_income",
  "loan_approval_distribution",
];

const AMOUNT_COLUMNS = [
  ["savings_amount", "Savings Amount"],
  ["sangha_loan", "Sangha Loan"],
  ["service_charges", "Service Charges"],
  ["loan_repayment", "Loan Repayment"],
  ["sangha_expenses", "Sangha Expenses"],
  ["other_income", "Other Income"],
  ["loan_approval_distribution", "Loan Approval and Distribution"],
];

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const FIRST_YEAR = 1970;
const LAST_YEAR = new Date().getFullYear() + 10;
const YEARS = Array.from(
  { length: LAST_YEAR - FIRST_YEAR + 1 },
  (_, index) => String(FIRST_YEAR + index),
);
const MAX_AMOUNT_CENTS = 999999999999;

const blankAmounts = () =>
  Object.fromEntries(AMOUNT_FIELDS.map((field) => [field, ""]));

const createEmptyRow = (rowId) => ({
  rowId,
  day: "",
  month: "",
  year: "",
  sangha_id: "",
  sangha_code: "",
  member_id: "",
  members: [],
  loadingMembers: false,
  loadingRecord: false,
  recordFound: false,
  record_id: null,
  ...blankAmounts(),
});

const daysInMonth = (month, year) => {
  if (!month || !year) return 31;
  return new Date(Number(year), Number(month), 0).getDate();
};

const transactionDate = (row) => {
  if (!row.day || !row.month || !row.year) return "";
  const day = Number(row.day);
  const month = Number(row.month);
  const year = Number(row.year);
  if (day < 1 || day > daysInMonth(month, year)) return "";
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
};

const amountToCents = (value) => {
  if (value === "") return 0;
  if (!/^(?:\d+(?:\.\d{1,2})?|\.\d{1,2})$/.test(value)) return null;
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount < 0) return null;
  const cents = Math.round(amount * 100);
  return cents <= MAX_AMOUNT_CENTS ? cents : null;
};

const rowTotalCents = (row) => {
  let total = 0;
  for (const field of AMOUNT_FIELDS) {
    const cents = amountToCents(row[field]);
    if (cents === null) return null;
    total += cents;
  }
  return total;
};

const formatCents = (cents) => (cents / 100).toFixed(2);

const editableRows = (rows) =>
  rows.map((row) => [
    row.rowId,
    row.day,
    row.month,
    row.year,
    row.sangha_id,
    row.member_id,
    row.record_id,
    ...AMOUNT_FIELDS.map((field) => row[field]),
  ]);

const requestErrorMessage = (error, fallback) => {
  const detail = error.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg).filter(Boolean).join(", ") || fallback;
  }
  return typeof detail === "string" ? detail : fallback;
};

export default function ResolutionFeature() {
  const [isOpen, setIsOpen] = useState(false);
  const [sanghas, setSanghas] = useState([]);
  const [rows, setRows] = useState([]);
  const [initialRows, setInitialRows] = useState([]);
  const [loadingSanghas, setLoadingSanghas] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const rowCounter = useRef(0);
  const memberRequestVersions = useRef(new Map());
  const recordRequestVersions = useRef(new Map());

  const hasChanges = useMemo(
    () =>
      JSON.stringify(editableRows(rows)) !==
      JSON.stringify(editableRows(initialRows)),
    [rows, initialRows],
  );

  const requestClose = useCallback(() => {
    if (saving) return;
    if (
      hasChanges &&
      !window.confirm("Discard your unsaved resolution changes?")
    ) {
      return;
    }
    setIsOpen(false);
    setError("");
  }, [hasChanges, saving]);
  const requestCloseRef = useRef(requestClose);

  useEffect(() => {
    requestCloseRef.current = requestClose;
  }, [requestClose]);

  useEffect(() => {
    if (!isOpen) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event) => {
      if (event.key === "Escape") requestCloseRef.current();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  const updateRow = (rowId, changes) => {
    setRows((currentRows) =>
      currentRows.map((row) =>
        row.rowId === rowId ? { ...row, ...changes } : row,
      ),
    );
  };

  const invalidateRecordRequest = (rowId) => {
    const version = (recordRequestVersions.current.get(rowId) || 0) + 1;
    recordRequestVersions.current.set(rowId, version);
    return version;
  };

  const fetchMembers = async (rowId, sanghaId) => {
    const version = (memberRequestVersions.current.get(rowId) || 0) + 1;
    memberRequestVersions.current.set(rowId, version);
    updateRow(rowId, { loadingMembers: true });

    try {
      const response = await api.get(`/resolutions/sanghas/${sanghaId}/members`);
      if (memberRequestVersions.current.get(rowId) !== version) return;
      setRows((currentRows) =>
        currentRows.map((row) =>
          row.rowId === rowId && row.sangha_id === sanghaId
            ? { ...row, members: response.data || [], loadingMembers: false }
            : row,
        ),
      );
    } catch (requestError) {
      if (memberRequestVersions.current.get(rowId) !== version) return;
      console.error("Unable to load members for resolution row:", requestError);
      setError(
        requestErrorMessage(
          requestError,
          "Unable to load members for the selected Sangha.",
        ),
      );
      updateRow(rowId, { members: [], loadingMembers: false });
    }
  };

  const fetchExistingRecord = async (rowId, row, dateValue) => {
    const version = invalidateRecordRequest(rowId);
    updateRow(rowId, {
      ...blankAmounts(),
      loadingRecord: true,
      recordFound: false,
    });

    try {
      const response = await api.get("/resolutions/lookup", {
        params: {
          transaction_date: dateValue,
          sangha_id: row.sangha_id,
          member_id: row.member_id,
        },
      });
      if (recordRequestVersions.current.get(rowId) !== version) return;
      const record = response.data;
      const amounts = Object.fromEntries(
        AMOUNT_FIELDS.map((field) => [
          field,
          record ? String(record[field] ?? "") : "",
        ]),
      );
      const resolvedRecordId = record
        ? row.record_id ?? record.id
        : row.record_id;
      setRows((currentRows) =>
        currentRows.map((currentRow) => {
          if (
            currentRow.rowId !== rowId ||
            transactionDate(currentRow) !== dateValue ||
            currentRow.sangha_id !== row.sangha_id ||
            currentRow.member_id !== row.member_id
          ) {
            return currentRow;
          }
          return {
            ...currentRow,
            ...amounts,
            record_id: resolvedRecordId,
            loadingRecord: false,
            recordFound: Boolean(record),
          };
        }),
      );
      if (record) {
        setInitialRows((currentRows) =>
          currentRows.map((currentRow) =>
            currentRow.rowId === rowId
              ? {
                  ...currentRow,
                  day: row.day,
                  month: row.month,
                  year: row.year,
                  sangha_id: row.sangha_id,
                  member_id: row.member_id,
                  record_id: resolvedRecordId,
                  ...amounts,
                }
              : currentRow,
          ),
        );
      }
    } catch (requestError) {
      if (recordRequestVersions.current.get(rowId) !== version) return;
      console.error("Unable to look up an existing resolution:", requestError);
      setError(
        requestErrorMessage(
          requestError,
          "Unable to check for an existing resolution record.",
        ),
      );
      updateRow(rowId, { loadingRecord: false });
    }
  };

  const openModal = async () => {
    setNotice("");
    setError("");
    setIsOpen(true);
    setLoadingSanghas(true);
    setSanghas([]);
    rowCounter.current += 1;
    const initialRow = createEmptyRow(`resolution-row-${rowCounter.current}`);
    setRows([initialRow]);
    setInitialRows([initialRow]);
    memberRequestVersions.current.clear();
    recordRequestVersions.current.clear();
    try {
      const response = await api.get("/resolutions/sanghas");
      setSanghas(response.data || []);
    } catch (requestError) {
      console.error("Unable to load Sanghas for resolutions:", requestError);
      setError(
        requestErrorMessage(
          requestError,
          "Unable to load the Sanghas available to you.",
        ),
      );
    } finally {
      setLoadingSanghas(false);
    }
  };

  const addRow = () => {
    rowCounter.current += 1;
    setRows((currentRows) => [
      ...currentRows,
      createEmptyRow(`resolution-row-${rowCounter.current}`),
    ]);
    setError("");
  };

  const changeSangha = async (rowId, sanghaId) => {
    const sangha = sanghas.find((item) => String(item.id) === sanghaId);
    const version = (memberRequestVersions.current.get(rowId) || 0) + 1;
    memberRequestVersions.current.set(rowId, version);
    invalidateRecordRequest(rowId);
    updateRow(rowId, {
      sangha_id: sanghaId,
      sangha_code: sangha?.code || "",
      member_id: "",
      members: [],
      loadingMembers: false,
      loadingRecord: false,
      recordFound: false,
      ...blankAmounts(),
    });
    setError("");
    if (sanghaId) await fetchMembers(rowId, sanghaId);
  };

  const changeDatePart = (row, field, value) => {
    const updatedRow = { ...row, [field]: value };
    if (
      field !== "day" &&
      updatedRow.day &&
      Number(updatedRow.day) > daysInMonth(updatedRow.month, updatedRow.year)
    ) {
      updatedRow.day = "";
    }
    invalidateRecordRequest(row.rowId);
    updateRow(row.rowId, {
      ...updatedRow,
      ...blankAmounts(),
      loadingRecord: false,
      recordFound: false,
    });
    setError("");
    const dateValue = transactionDate(updatedRow);
    if (dateValue && updatedRow.sangha_id && updatedRow.member_id) {
      fetchExistingRecord(row.rowId, updatedRow, dateValue);
    }
  };

  const changeMember = (row, memberId) => {
    const updatedRow = {
      ...row,
      member_id: memberId,
      ...blankAmounts(),
      loadingRecord: false,
      recordFound: false,
    };
    invalidateRecordRequest(row.rowId);
    updateRow(row.rowId, updatedRow);
    setError("");
    const dateValue = transactionDate(updatedRow);
    if (dateValue && updatedRow.sangha_id && memberId) {
      fetchExistingRecord(row.rowId, updatedRow, dateValue);
    }
  };

  const changeAmount = (rowId, field, value) => {
    updateRow(rowId, { [field]: value });
    setError("");
  };

  const submit = async (event) => {
    event.preventDefault();
    if (saving || loadingSanghas) return;
    setError("");
    if (!rows.length) {
      setError("Click + ADD to create at least one resolution row.");
      return;
    }

    const submissionKeys = new Set();
    const payloadRows = [];
    for (const [index, row] of rows.entries()) {
      const dateValue = transactionDate(row);
      if (!dateValue) {
        setError(`Select a valid Day, Month, and Year in row ${index + 1}.`);
        return;
      }
      if (!row.sangha_id || !row.member_id) {
        setError(`Select a Sangha and member in row ${index + 1}.`);
        return;
      }
      if (row.loadingMembers || row.loadingRecord) {
        setError(`Wait for the data in row ${index + 1} to finish loading.`);
        return;
      }

      const key = `${dateValue}:${row.sangha_id}:${row.member_id}`;
      if (submissionKeys.has(key)) {
        setError(
          `Rows cannot repeat the same date, Sangha, and member (row ${index + 1}).`,
        );
        return;
      }
      submissionKeys.add(key);

      const amounts = {};
      let totalCents = 0;
      for (const field of AMOUNT_FIELDS) {
        const cents = amountToCents(row[field]);
        if (cents === null) {
          setError(
            `Enter a valid non-negative amount with up to two decimals in row ${index + 1}.`,
          );
          return;
        }
        totalCents += cents;
        amounts[field] = formatCents(cents);
      }
      if (totalCents > MAX_AMOUNT_CENTS) {
        setError(`The total in row ${index + 1} is too large.`);
        return;
      }

      payloadRows.push({
        ...(row.record_id ? { id: Number(row.record_id) } : {}),
        transaction_date: dateValue,
        sangha_id: Number(row.sangha_id),
        member_id: Number(row.member_id),
        ...amounts,
        total_amount_transaction: formatCents(totalCents),
      });
    }

    setSaving(true);
    try {
      const response = await api.put("/resolutions/bulk", {
        rows: payloadRows,
      });
      const savedCount = response.data.saved_count;
      setNotice(
        `${savedCount} resolution row${savedCount === 1 ? "" : "s"} saved successfully.`,
      );
      setIsOpen(false);
    } catch (requestError) {
      console.error("Unable to submit resolution records:", requestError);
      setError(
        requestErrorMessage(
          requestError,
          "Unable to save resolution records. Your changes are still available.",
        ),
      );
    } finally {
      setSaving(false);
    }
  };

  const yearOptions = YEARS.map((year) => (
    <option key={year} value={year}>
      {year}
    </option>
  ));

  return (
    <>
      <div className="resolution-launcher">
        {notice && (
          <div className="resolution-launcher__notice" role="status">
            {notice}
          </div>
        )}
        <button
          type="button"
          className="resolution-launcher__button"
          onClick={openModal}
        >
          Resolve
        </button>
      </div>

      {isOpen && (
        <div
          className="resolution-overlay"
          onClick={(event) => {
            if (event.target === event.currentTarget) requestClose();
          }}
        >
          <section
            className="resolution-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="resolution-modal-title"
          >
            <header className="resolution-modal__header">
              <div>
                <h2 id="resolution-modal-title">Resolution Management</h2>
                <p>Enter one member transaction per spreadsheet row.</p>
              </div>
            </header>

            <form className="resolution-modal__form" onSubmit={submit}>
              <div className="resolution-modal__body">
                <div className="resolution-toolbar">
                  <div className="resolution-toolbar__hint">
                    {loadingSanghas
                      ? "Loading available Sanghas…"
                      : `${rows.length} row${rows.length === 1 ? "" : "s"}`}
                  </div>
                  <button
                    type="button"
                    className="resolution-add-btn"
                    onClick={addRow}
                    disabled={loadingSanghas || saving || sanghas.length === 0}
                  >
                    + ADD
                  </button>
                </div>

                {error && (
                  <div className="resolution-modal__error" role="alert">
                    {error}
                  </div>
                )}

                {!loadingSanghas && sanghas.length === 0 ? (
                  <div className="resolution-modal__empty">
                    No Sanghas are assigned to your account.
                  </div>
                ) : rows.length === 0 ? (
                  <div className="resolution-modal__empty">
                    Click + ADD to create your first transaction row.
                  </div>
                ) : (
                  <div className="resolution-table-scroll">
                    <table className="resolution-table">
                      <thead>
                        <tr>
                          <th scope="col">Day</th>
                          <th scope="col">Month</th>
                          <th scope="col">Year</th>
                          <th scope="col">Sangha Name</th>
                          <th scope="col">Sangha Code</th>
                          <th scope="col">Members</th>
                          {AMOUNT_COLUMNS.map(([, label]) => (
                            <th scope="col" key={label}>
                              {label}
                            </th>
                          ))}
                          <th scope="col">Total Amount Transaction</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((row, index) => {
                          const totalCents = rowTotalCents(row);
                          const dayOptions = Array.from(
                            {
                              length: daysInMonth(row.month, row.year),
                            },
                            (_, day) => String(day + 1),
                          );

                          return (
                            <tr key={row.rowId}>
                              <td>
                                <select
                                  aria-label={`Day, row ${index + 1}`}
                                  value={row.day}
                                  onChange={(event) =>
                                    changeDatePart(
                                      row,
                                      "day",
                                      event.target.value,
                                    )
                                  }
                                  disabled={
                                    saving || !row.month || !row.year
                                  }
                                >
                                  <option value="">Day</option>
                                  {dayOptions.map((day) => (
                                    <option key={day} value={day}>
                                      {day}
                                    </option>
                                  ))}
                                </select>
                              </td>
                              <td>
                                <select
                                  aria-label={`Month, row ${index + 1}`}
                                  value={row.month}
                                  onChange={(event) =>
                                    changeDatePart(
                                      row,
                                      "month",
                                      event.target.value,
                                    )
                                  }
                                  disabled={saving}
                                >
                                  <option value="">Month</option>
                                  {MONTHS.map((month, monthIndex) => (
                                    <option
                                      key={month}
                                      value={String(monthIndex + 1)}
                                    >
                                      {month}
                                    </option>
                                  ))}
                                </select>
                              </td>
                              <td>
                                <select
                                  aria-label={`Year, row ${index + 1}`}
                                  value={row.year}
                                  onChange={(event) =>
                                    changeDatePart(
                                      row,
                                      "year",
                                      event.target.value,
                                    )
                                  }
                                  disabled={saving}
                                >
                                  <option value="">Year</option>
                                  {yearOptions}
                                </select>
                              </td>
                              <td>
                                <select
                                  aria-label={`Sangha Name, row ${index + 1}`}
                                  value={row.sangha_id}
                                  onChange={(event) =>
                                    changeSangha(
                                      row.rowId,
                                      event.target.value,
                                    )
                                  }
                                  disabled={saving || loadingSanghas}
                                >
                                  <option value="">Select Sangha</option>
                                  {sanghas.map((sangha) => (
                                    <option
                                      key={sangha.id}
                                      value={String(sangha.id)}
                                    >
                                      {sangha.name}
                                    </option>
                                  ))}
                                </select>
                              </td>
                              <td>
                                <span className="resolution-code">
                                  {row.sangha_code || "—"}
                                </span>
                              </td>
                              <td>
                                <select
                                  aria-label={`Member, row ${index + 1}`}
                                  value={row.member_id}
                                  onChange={(event) =>
                                    changeMember(row, event.target.value)
                                  }
                                  disabled={
                                    saving ||
                                    !row.sangha_id ||
                                    row.loadingMembers
                                  }
                                >
                                  <option value="">
                                    {row.loadingMembers
                                      ? "Loading members…"
                                      : row.sangha_id
                                        ? "Select member"
                                        : "Select Sangha first"}
                                  </option>
                                  {row.members.map((member) => (
                                    <option
                                      key={member.id}
                                      value={String(member.id)}
                                    >
                                      {member.name}
                                    </option>
                                  ))}
                                </select>
                                {row.loadingRecord && (
                                  <small className="resolution-cell-status">
                                    Checking saved record…
                                  </small>
                                )}
                                {row.recordFound && !row.loadingRecord && (
                                  <small className="resolution-cell-status">
                                    Existing record loaded
                                  </small>
                                )}
                              </td>
                              {AMOUNT_COLUMNS.map(([field, label]) => (
                                <td key={field}>
                                  <input
                                    type="number"
                                    inputMode="decimal"
                                    min="0"
                                    max="9999999999.99"
                                    step="0.01"
                                    aria-label={`${label}, row ${index + 1}`}
                                    value={row[field]}
                                    onChange={(event) =>
                                      changeAmount(
                                        row.rowId,
                                        field,
                                        event.target.value,
                                      )
                                    }
                                    disabled={saving || row.loadingRecord}
                                  />
                                </td>
                              ))}
                              <td>
                                <output
                                  className="resolution-total"
                                  aria-label={`Total Amount Transaction, row ${index + 1}`}
                                >
                                  {totalCents === null
                                    ? "—"
                                    : formatCents(totalCents)}
                                </output>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

              </div>

              <footer className="resolution-modal__footer">
                <button
                  type="button"
                  className="resolution-modal__cancel"
                  onClick={requestClose}
                  disabled={saving}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="resolution-modal__submit"
                  disabled={saving || loadingSanghas}
                >
                  {saving ? "Saving…" : "Save & Submit"}
                </button>
              </footer>
            </form>
          </section>
        </div>
      )}
    </>
  );
}
