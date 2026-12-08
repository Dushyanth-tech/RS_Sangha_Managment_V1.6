import { useEffect, useState } from "react";
import Sidebar from "./components/Sidebar";
import Topbar from "../../../Common_Component/Topbar";
import Overview from "./pages/Overview";
import ManageAdmins from "./pages/ManageAdmins";
import ManageSanghas from "./pages/ManageSanghas";
import ManageMembers from "./pages/ManageMembers";
import SanghaSavingsAccount from "./pages/SanghaSavingsAccount";
import SubadminRequests from "./pages/SubadminRequests";
import ActivityLog from "./pages/ActivityLog";
import ManageNotifications from "./pages/ManageNotifications";
import SettingsPage from "../Member/pages/SettingsPage";
import HelpSupport from "../../../Common_Component/HelpSupport";
import "./SuperAdminDashboard.css";

const PAGES = {
  overview: Overview,
  admins: ManageAdmins,
  sanghas: ManageSanghas,
  members: ManageMembers,
  SavingsAccount: SanghaSavingsAccount,
  "subadmin-requests": SubadminRequests,
  notifications: ManageNotifications,
  "activity-log": ActivityLog,
  settings: SettingsPage,
  help: HelpSupport,
};

const SuperAdminDashboard = () => {
  const [activePage, setActivePage] = useState("overview");
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem("user") || "{}"); } catch { return {}; }
  });
  const [drawerOpen, setDrawerOpen] = useState(false);
  

  const handleLogout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    window.location.href = "/auth"; // Redirect to login page
  };

  const ActivePageComponent = PAGES[activePage] ?? Overview;
  const navigateToPage = (page) => {
    setActivePage(page);
    setDrawerOpen(false);
  };

  // Mobile drawer: close on Escape and keep the page behind it from scrolling.
  useEffect(() => {
    if (!drawerOpen) return undefined;
    const onKeyDown = (e) => { if (e.key === "Escape") setDrawerOpen(false); };
    document.addEventListener("keydown", onKeyDown);
    const lock = window.matchMedia("(max-width: 900px)").matches;
    const previousOverflow = document.body.style.overflow;
    if (lock) document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      if (lock) document.body.style.overflow = previousOverflow;
    };
  }, [drawerOpen]);

  return (
    <>
    <div className="sa-shell">
      {drawerOpen && (
        <button
          type="button"
          className="sa-shell__scrim"
          aria-label="Close navigation"
          onClick={() => setDrawerOpen(false)}
        />
      )}
      <Sidebar
        activePage={activePage}
        onNavigate={navigateToPage}
        collapsed={false}
        drawerOpen={drawerOpen}
      />
      <div className="sa-shell__main">
        <Topbar
          user={user}
          onLogout={handleLogout}
          onMenuClick={() => setDrawerOpen((open) => !open)}
          menuOpen={drawerOpen}
        />

        <main className="sa-shell__content">
          <ActivePageComponent
            onLogout={activePage === "settings" ? handleLogout : undefined}
            onProfileUpdated={setUser}
            onNavigate={navigateToPage}
          />
        </main>
      </div>
    </div>
    </>
  );
};

export default SuperAdminDashboard;