import { useEffect, useState } from "react";
import Sidebar from "./components/Sidebar";
import Topbar from "../../../Common_Component/Topbar";
import Overview from "./pages/Overview";
import ManageSanghas from "./pages/ManageSanghas";
import ManageMembers from "../SuperAdmin/pages/ManageMembers";
import SanghaSavingsAccount from "./pages/SanghaSavingsAccount";
import ManageNotifications from "../SuperAdmin/pages/ManageNotifications";
import AdminRequests from "./pages/AdminRequests";
import SettingsPage from "../Member/pages/SettingsPage";
import HelpSupport from "../../../Common_Component/HelpSupport";
import "../SuperAdmin/SuperAdminDashboard.css"; // reuse the sa- theme tokens/layout

const PAGES = {
  overview: Overview,
  sanghas: ManageSanghas,
  members: ManageMembers,
  SavingsAccount: SanghaSavingsAccount,
  notifications: ManageNotifications,
  "admin-requests": AdminRequests,
  settings: SettingsPage,
  help: HelpSupport,
};

const AdminDashboard = () => {
  const [activePage, setActivePage] = useState("overview");
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem("user") || "{}"); } catch { return {}; }
  });
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleLogout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    window.location.href = "/auth";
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
          />
        </main>
      </div>
    </div>
    </>
  );
};

export default AdminDashboard;