import { useCallback, useState, useEffect } from "react";
import api from "../../../../api/axiosInstance"
import {
  Users,
  Building2,
  Mail,
  UserRound,
  BadgeCheck,
  BadgeX,
  FileSpreadsheet,
} from "lucide-react";
import StatsCard from "../../../../Common_Component/StatsCard";
import ResolutionFeature from "../../../../Common_Component/ResolutionFeature";
import SanghaReportModal from "../../../../Common_Component/SanghaReportModal";
import SanghaInsights from "./SanghaInsights";
import "./Overview.css";


export default function Overview({ onNavigate }) {
  const [reportOpen, setReportOpen] = useState(false);
  const [stats, setStats] = useState({
    totalAdmins: null,
    totalSanghas: null,
    pendingRequests: null,
    totalMembers: null,
    verifiedMembers: null,
    unverifiedMembers: null,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchStats = useCallback(async () => {
    try {
      const res = await api.get("/overview")
      setStats(res.data);
      setError(null);
    } catch (error) {
      console.error("Error fetching stats:", error);
      if (error.response) console.log("Backend error:", error.response.data);
      setError("Could not load dashboard stats");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(fetchStats);
  }, [fetchStats]);

  return (
    <div className="sa-page sa-overview-page">
      <div className="sa-overview-actions">
        <button
          id="sangha-report-launcher"
          type="button"
          className="sa-btn-primary"
          onClick={() => setReportOpen(true)}
        >
          <FileSpreadsheet size={17} />
          Sangha&apos;s Report
        </button>
        <ResolutionFeature />
      </div>
      {error && <p className="sa-error">{error}</p>}

      <div className="sa-stats-grid">
        <StatsCard
          label="Total Admins"
          value={loading ? "…" : stats.totalAdmins}
          icon={<Users size={20} />}
        />

        <StatsCard
          label="Total Sanghas"
          value={loading ? "…" : stats.totalSanghas}
          icon={<Building2 size={20} />}
        />

        <StatsCard
          label="Pending Requests"
          value={loading ? "…" : stats.pendingRequests}
          icon={<Mail size={20} />}
        />

        <StatsCard
          label="Total Members"
          value={loading ? "…" : stats.totalMembers}
          icon={<UserRound size={20} />}
        />

        <StatsCard
          label="Verified Members"
          value={loading ? "…" : stats.verifiedMembers}
          icon={<BadgeCheck size={20} color="#16a34a" strokeWidth={2} />}
        />

        <StatsCard
          label="Unverified Members"
          value={loading ? "…" : stats.unverifiedMembers}
          icon={<BadgeX size={20} color="#dc2626" strokeWidth={2} />}
        />
      </div>

      <SanghaInsights
        onNavigate={onNavigate}
        onViewAll={() => setReportOpen(true)}
      />
      {reportOpen && (
        <SanghaReportModal onClose={() => setReportOpen(false)} />
      )}
    </div>
  );
}
