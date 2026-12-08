import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api from "../../../../api/axiosInstance";
import "./SanghaInsights.css";

const CHART_COLORS = {
  primary: "#4f46a5",
  secondary: "#b9b3df",
  verified: "#23804b",
  unverified: "#e2bd7a",
};

function isInsightsPayload(data) {
  return (
    data &&
    Array.isArray(data.members_growth) &&
    data.members_growth.every(
      (item) =>
        typeof item.month === "string" && Number.isFinite(item.count),
    ) &&
    Array.isArray(data.members_per_sangha) &&
    data.members_per_sangha.every(
      (item) =>
        Number.isFinite(item.sangha_id) &&
        typeof item.sangha_name === "string" &&
        Number.isFinite(item.member_count),
    ) &&
    Number.isFinite(data.verification?.verified) &&
    Number.isFinite(data.verification?.unverified) &&
    Array.isArray(data.latest_resolutions) &&
    data.latest_resolutions.every(
      (item) =>
        Number.isFinite(item.id) &&
        typeof item.sangha_name === "string" &&
        typeof item.title === "string" &&
        typeof item.created_at === "string",
    )
  );
}

function formatMonth(month) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en", { month: "short" }).format(
    new Date(year, monthNumber - 1, 1),
  );
}

function formatFullMonth(month) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en", {
    month: "long",
    year: "numeric",
  }).format(new Date(year, monthNumber - 1, 1));
}

function formatRelativeDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";

  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  const units = [
    ["year", 60 * 60 * 24 * 365],
    ["month", 60 * 60 * 24 * 30],
    ["week", 60 * 60 * 24 * 7],
    ["day", 60 * 60 * 24],
    ["hour", 60 * 60],
    ["minute", 60],
  ];
  const relativeTime = new Intl.RelativeTimeFormat("en", { numeric: "always" });

  for (const [unit, unitSeconds] of units) {
    if (Math.abs(seconds) >= unitSeconds) {
      return relativeTime.format(Math.round(seconds / unitSeconds), unit);
    }
  }

  return relativeTime.format(seconds, "second");
}

function formatFullDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function InsightCard({
  title,
  subtitle,
  action,
  loading,
  error,
  empty,
  onRetry,
  children,
}) {
  let content = children;

  if (loading) {
    content = (
      <div className="si-skeleton" role="status" aria-label="Loading insights">
        <span />
        <span />
        <span />
        <span />
      </div>
    );
  } else if (error) {
    content = (
      <div className="si-state si-state--error" role="alert">
        <p>Insights could not be loaded.</p>
        <button type="button" className="si-retry" onClick={onRetry}>
          Retry
        </button>
      </div>
    );
  } else if (empty) {
    content = <div className="si-state">No data yet</div>;
  }

  return (
    <section className="si-card" aria-busy={loading}>
      <header className="si-card__header">
        <div className="si-card__heading">
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action}
      </header>
      {content}
    </section>
  );
}

export default function SanghaInsights({ onNavigate, onViewAll }) {
  const [state, setState] = useState({
    data: null,
    loading: true,
    error: false,
  });
  const requestId = useRef(0);

  const fetchInsights = useCallback(async () => {
    const currentRequestId = ++requestId.current;
    setState((previous) => ({
      ...previous,
      loading: previous.data === null,
      error: false,
    }));

    try {
      const response = await api.get("/dashboard/insights");
      if (!isInsightsPayload(response.data)) {
        throw new Error("The dashboard insights response is invalid.");
      }
      if (currentRequestId !== requestId.current) return;

      setState({ data: response.data, loading: false, error: false });
    } catch (error) {
      if (currentRequestId !== requestId.current) return;
      console.error("Could not load Sangha insights:", error);
      setState({ data: null, loading: false, error: true });
    }
  }, []);

  useEffect(() => {
    void fetchInsights();
    window.addEventListener("focus", fetchInsights);
    return () => {
      window.removeEventListener("focus", fetchInsights);
      requestId.current += 1;
    };
  }, [fetchInsights]);

  const insights = state.data;
  const members_growth = insights?.members_growth ?? [];
  const members_per_sangha = insights?.members_per_sangha ?? [];
  const verification = insights?.verification;
  const latest_resolutions = insights?.latest_resolutions ?? [];
  const hasGrowth = members_growth.some((item) => item.count > 0);
  const hasSanghaMembers = members_per_sangha.some(
    (item) => item.member_count > 0,
  );
  const verificationTotal = verification
    ? verification.verified + verification.unverified
    : 0;
  const verificationData = [
    {
      name: "Verified",
      count: verification?.verified ?? 0,
      color: CHART_COLORS.verified,
    },
    {
      name: "Unverified",
      count: verification?.unverified ?? 0,
      color: CHART_COLORS.unverified,
    },
  ];

  return (
    <div className="si-grid">
      <InsightCard
        title="Members Growth"
        subtitle="Members joining a Sangha by month"
        loading={state.loading}
        error={state.error}
        empty={Boolean(insights) && !hasGrowth}
        onRetry={fetchInsights}
      >
        <div className="si-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={members_growth}
              margin={{ top: 8, right: 12, bottom: 0, left: -18 }}
            >
              <CartesianGrid stroke="var(--line)" strokeDasharray="3 3" />
              <XAxis
                dataKey="month"
                tickFormatter={formatMonth}
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                allowDecimals={false}
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                labelFormatter={formatFullMonth}
                formatter={(value) => [value, "Members"]}
              />
              <Line
                type="monotone"
                dataKey="count"
                name="Members"
                stroke={CHART_COLORS.primary}
                strokeWidth={3}
                dot={{ r: 3, fill: CHART_COLORS.primary }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </InsightCard>

      <InsightCard
        title="Members per Sangha"
        subtitle="Top 8 by current member count"
        loading={state.loading}
        error={state.error}
        empty={Boolean(insights) && !hasSanghaMembers}
        onRetry={fetchInsights}
      >
        <div className="si-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={members_per_sangha}
              layout="vertical"
              margin={{ top: 4, right: 12, bottom: 0, left: 0 }}
            >
              <CartesianGrid
                stroke="var(--line)"
                strokeDasharray="3 3"
                horizontal={false}
              />
              <XAxis
                type="number"
                allowDecimals={false}
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                type="category"
                dataKey="sangha_name"
                width={100}
                tickFormatter={(name) =>
                  name.length > 15 ? `${name.slice(0, 14)}…` : name
                }
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip formatter={(value) => [value, "Members"]} />
              <Bar
                dataKey="member_count"
                name="Members"
                fill={CHART_COLORS.primary}
                radius={[0, 5, 5, 0]}
                maxBarSize={20}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </InsightCard>

      <InsightCard
        title="Verification Progress"
        subtitle={`${verificationTotal.toLocaleString()} members`}
        action={
          <button
            type="button"
            className="si-link"
            onClick={() => onNavigate?.("members")}
          >
            Verify now
          </button>
        }
        loading={state.loading}
        error={state.error}
        empty={Boolean(insights) && verificationTotal === 0}
        onRetry={fetchInsights}
      >
        <div className="si-verification">
          <div className="si-verification__chart">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={verificationData}
                  dataKey="count"
                  nameKey="name"
                  innerRadius="58%"
                  outerRadius="82%"
                  paddingAngle={3}
                  stroke="none"
                >
                  {verificationData.map((item) => (
                    <Cell key={item.name} fill={item.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(value, name) => [value, name]} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="si-legend">
            {verificationData.map((item) => (
              <li key={item.name}>
                <span
                  className="si-legend__dot"
                  style={{ backgroundColor: item.color }}
                />
                <span>{item.name}</span>
                <strong>{item.count.toLocaleString()}</strong>
              </li>
            ))}
          </ul>
        </div>
      </InsightCard>

      <InsightCard
        title="Latest Resolutions"
        action={
          <button type="button" className="si-link" onClick={onViewAll}>
            View all
          </button>
        }
        loading={state.loading}
        error={state.error}
        empty={Boolean(insights) && latest_resolutions.length === 0}
        onRetry={fetchInsights}
      >
        <ul className="si-resolution-list">
          {latest_resolutions.map((record) => (
            <li className="si-resolution" key={record.id}>
              <div className="si-resolution__details">
                <strong title={record.title}>{record.title}</strong>
                <span>{record.sangha_name}</span>
              </div>
              <time
                dateTime={record.created_at}
                title={formatFullDate(record.created_at)}
              >
                {formatRelativeDate(record.created_at)}
              </time>
            </li>
          ))}
        </ul>
      </InsightCard>
    </div>
  );
}
