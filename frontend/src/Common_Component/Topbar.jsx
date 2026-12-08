import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Search, LogOut, Menu, X, ChevronDown } from "lucide-react";
import api from "../api/axiosInstance";
import GlobalSearchModal from "../Pages/Dashboard/SuperAdmin/Modal/GlobalSearchModal";
import "./Topbar.css";

// Same localStorage structure as before, with a safe fallback for missing/invalid data
const readUser = () => {
  try {
    return JSON.parse(localStorage.getItem("user")) || {};
  } catch {
    return {};
  }
};

export default function Topbar({
  onLogout,
  user: providedUser,
  onMenuClick,
  menuOpen = false,
}) {
  const user = providedUser || readUser();
  const fullname = user.fullname || "";
  const initial = fullname ? fullname.charAt(0).toUpperCase() : "?";
  const [category, setCategory] = useState("Admin");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState(null);
  const [detailType, setDetailType] = useState("");
  const requestId = useRef(0);
  const headerRef = useRef(null);
  const searchRef = useRef(null);
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    const handlePointerDown = (event) => {
      if (searchRef.current && !searchRef.current.contains(event.target)) {
        setSearchOpen(false);
      }
    };
    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, []);

  useLayoutEffect(() => {
    const header = headerRef.current;
    const shell = header?.closest(".sa-shell");
    if (!header || !shell) return undefined;

    const updateHeaderHeight = () => {
      shell.style.setProperty(
        "--dashboard-topbar-height",
        `${header.getBoundingClientRect().height}px`,
      );
    };
    updateHeaderHeight();

    const resizeObserver = typeof ResizeObserver === "undefined"
      ? null
      : new ResizeObserver(updateHeaderHeight);
    resizeObserver?.observe(header);
    window.addEventListener("resize", updateHeaderHeight);

    return () => {
      resizeObserver?.disconnect();
      window.removeEventListener("resize", updateHeaderHeight);
      shell.style.removeProperty("--dashboard-topbar-height");
    };
  }, []);

  useEffect(() => {
    const id = ++requestId.current;
    if (user.role !== "superadmin" || !category || !query.trim()) {
      return undefined;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.get("/superadmin/global-search", { params: { category, q: query.trim() } });
        if (id === requestId.current) setResults(res.data.results || []);
      } catch {
        if (id === requestId.current) setResults([]);
      } finally {
        if (id === requestId.current) setLoading(false);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [category, query, user.role]);

  const openDetail = async (row) => {
    try {
      const res = await api.get(`/superadmin/global-search/${category}/${row.id}`);
      setDetailType(category);
      setDetail(res.data);
    } catch (error) {
      console.error("Unable to load details:", error);
    }
  };

  const clearSearch = () => {
    setQuery("");
    setResults([]);
    setLoading(false);
    setSearchOpen(false);
  };

  return (
    <header className="tb" ref={headerRef}>
      {onMenuClick && (
        <button
          type="button"
          className="tb__menu"
          onClick={onMenuClick}
          aria-label={menuOpen ? "Close navigation" : "Open navigation"}
          aria-expanded={menuOpen}
        >
          {menuOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      )}
      {user.role === "superadmin" ? (
        <div className="tb__search" ref={searchRef}>
          <div className="tb__search-control">
            <Search className="tb__search-icon" size={20} aria-hidden="true" />
            <input
              className="tb__search-input"
              type="search"
              placeholder={category ? `Search ${category.toLowerCase()}...` : "Select a category to search"}
              aria-label="Global superadmin search"
              value={query}
              onFocus={() => setSearchOpen(true)}
              onChange={(event) => {
                setQuery(event.target.value);
                setResults([]);
                setLoading(false);
                setSearchOpen(true);
              }}
            />
            {query && (
              <button
                type="button"
                className="tb__search-clear"
                onClick={clearSearch}
                aria-label="Clear search"
                title="Clear search"
              >
                <X size={16} aria-hidden="true" />
              </button>
            )}
            <span className="tb__search-divider" aria-hidden="true" />
            <label className="tb__search-select">
              <span className="tb__search-select-label">Search category</span>
              <select
                className="tb__search-category"
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setResults([]);
                  setLoading(false);
                  setSearchOpen(true);
                }}
                aria-label="Search category"
              >
                <option value="Admin">Admin</option>
                <option value="Sangha">Sanghas</option>
                <option value="Member">Members</option>
              </select>
              <ChevronDown className="tb__search-chevron" size={15} aria-hidden="true" />
            </label>
          </div>
          {searchOpen && category && query.trim() && (
            <div className="tb__search-results">
              {loading ? <div className="tb__search-status">Loading...</div> : results.length ? results.map((row) => (
                <div className="tb__search-result" key={row.id}>
                  <span>{row.name}</span>
                  <button type="button" onClick={() => openDetail(row)}>View</button>
                </div>
              )) : <div className="tb__search-status">No matching records found</div>}
            </div>
          )}
          {detail && <GlobalSearchModal type={detailType} data={detail} onClose={() => setDetail(null)} />}
        </div>
      ) : (
        <div className="tb__search">
          <div className="tb__search-control tb__search-control--basic">
            <Search className="tb__search-icon" size={20} aria-hidden="true" />
            <input className="tb__search-input" type="search" placeholder="Search..." aria-label="Search" />
          </div>
        </div>
      )}

      <div className="tb__profile">
        <div className="tb__avatar" aria-hidden="true">
          {initial}
        </div>
        {fullname && <span className="tb__name">{fullname}</span>}
      </div>

      <button
        type="button"
        className="tb__logout"
        onClick={onLogout}
        aria-label="Logout"
      >
        <LogOut size={16} className="tb__logout-icon" />
        <span className="tb__logout-text">Logout</span>
      </button>
    </header>
  );
}
