import { useCallback, useEffect, useMemo, useState } from "react";
import { Info } from "lucide-react";
import api from "../../../../api/axiosInstance"; // ⚠️ adjust to match this file's actual depth from src/
import DataTable from "../../../../Common_Component/DataTable";
import CreateSanghaModal from "../components/CreateSanghaModal";
import SanghaInfoModal from "../components/SanghaInfoModal";
import EditSanghaModal from "../../SuperAdmin/Modal/EditSanghaModal";
import "./ManageSanghas.css";

export default function ManageSanghas() {
  const [sanghas, setSanghas] = useState([]);
  const [fetching, setFetching] = useState(true);
  const [search, setSearch] = useState("");

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editTarget, setEditTarget] = useState(null);
  const [infoTarget, setInfoTarget] = useState(null);

  const [toast, setToast] = useState(null);
  const showToast = (message) => {
    setToast(message);
    setTimeout(() => setToast(null), 3000);
  };

  const fetchSanghas = useCallback(async () => {
    try {
      const res = await api.get(`/sanghas`);
      setSanghas(res.data);
    } catch (error) {
      console.error("Error fetching sanghas:", error);
    } finally {
      setFetching(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(fetchSanghas);
  }, [fetchSanghas]);

  const handleCreated = () => {
    setShowCreateModal(false);
    setFetching(true);
    fetchSanghas();
    showToast("Sangha created successfully");
  };

  const handleOpenEditModal = (row) => setEditTarget(row);
  const handleCloseEditModal = () => setEditTarget(null);

  const handleOpenInfoModal = (row) => setInfoTarget(row);
  const handleCloseInfoModal = () => setInfoTarget(null);

  const handleChanged = () => {
    setFetching(true);
    fetchSanghas();
  };

  const filteredSanghas = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return sanghas;

    return sanghas
      .map((sangha, index) => {
        const name = String(sangha.name || "").trim().toLowerCase();
        const matchPosition = name.indexOf(query);
        const priority = name === query ? 0 : matchPosition === 0 ? 1 : matchPosition > 0 ? 2 : -1;
        return { sangha, index, matchPosition, priority };
      })
      .filter(({ priority }) => priority >= 0)
      .sort((a, b) => a.priority - b.priority
        || (a.priority === 2 ? a.matchPosition - b.matchPosition : 0)
        || a.index - b.index)
      .map(({ sangha }) => sangha);
  }, [sanghas, search]);

  return (
    <div className="sa-page">
      <div className="sa-section__header">
        <h2 className="sa-section__title">Manage Sanghas</h2>

        <div className="sa-header__actions">
          <div className="sa-search">
            <svg
              className="sa-search__icon"
              viewBox="0 0 20 20"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              <circle cx="9" cy="9" r="6.5" stroke="currentColor" strokeWidth="1.6" />
              <path d="M14 14L18 18" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            <input
              className="sa-input sa-search__input"
              placeholder="Search sanghas by name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <button className="sa-btn-primary" onClick={() => setShowCreateModal(true)}>
            + Create Sangha
          </button>
        </div>
      </div>
      <div className="sa-scroll-table">
        <DataTable
          columns={[
            { key: "name", label: "Sangha Name" },
            { key: "code", label: "Code" },
            { key: "admin", label: "Admin", render: (row) => row.admin_name || "-" },
            { key: "members", label: "Members", render: (row) => row.membersCount ?? 0 },
          ]}
          rows={filteredSanghas}
          emptyText={
            fetching ? "Loading..." : search.trim() ? "No Sanghas found" : "No records found"
          }
          actions={(row) => (
            <div className="ms-actions">
              <button className="sa-btn-outline" onClick={() => handleOpenEditModal(row)}>
                Edit
              </button>
              <button
                type="button"
                className="ms-icon-btn"
                onClick={() => handleOpenInfoModal(row)}
                title="View full details"
                aria-label={`View details of ${row.name}`}
              >
                <Info size={18} strokeWidth={2} />
              </button>
            </div>
          )}
        />
      </div>

      {showCreateModal && (
        <CreateSanghaModal onClose={() => setShowCreateModal(false)} onCreated={handleCreated} />
      )}

      {editTarget && (
        <EditSanghaModal sangha={editTarget} onClose={handleCloseEditModal} onChanged={handleChanged} />
      )}

      {infoTarget && <SanghaInfoModal sangha={infoTarget} onClose={handleCloseInfoModal} />}

      {toast && <div className="sa-toast">{toast}</div>}
    </div>
  );
}