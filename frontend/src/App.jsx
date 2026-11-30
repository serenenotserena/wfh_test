import React, { useCallback, useEffect, useState } from "react";
import * as api from "./api.js";
import FilterBar from "./components/FilterBar.jsx";
import KpiCards from "./components/KpiCards.jsx";
import PacePanel from "./components/PacePanel.jsx";
import Breakdown from "./components/Breakdown.jsx";
import AddSaleForm from "./components/AddSaleForm.jsx";
import SalesTable from "./components/SalesTable.jsx";
import { currentMonthMYT } from "./dates.js";

export default function App() {
  const [filters, setFilters] = useState({ month: currentMonthMYT(), category: "", channel: "" });
  const [options, setOptions] = useState({ categories: [], channels: [], months: [] });
  const [summary, setSummary] = useState(null);
  const [sales, setSales] = useState([]);
  const [pace, setPace] = useState(null);
  const [daily, setDaily] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [s, list, p, d] = await Promise.all([
        api.getSummary(filters),
        api.getSales(filters),
        // Pace is per month (the target is monthly), so it needs a month.
        filters.month ? api.getPace(filters.month) : null,
        filters.month ? api.getDailyRevenue(filters.month) : null,
      ]);
      setSummary(s);
      setSales(list);
      setPace(p);
      setDaily(d);
    } catch (e) {
      setError(String(e.message || e));
    }
  }, [filters]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    api.getFilters().then(setOptions).catch(() => {});
  }, []);

  return (
    <div className="app">
      <header className="app-header">
        <h1>Sales KPI Dashboard</h1>
        <p className="subtitle">Ops finance overview · all amounts in RM</p>
      </header>

      {error && <div className="error">API error: {error}</div>}

      <FilterBar filters={filters} options={options} onChange={setFilters} />

      {summary && <KpiCards summary={summary} />}

      {summary && <PacePanel pace={pace} daily={daily} />}

      {summary && (
        <div className="grid-2">
          <Breakdown title="Revenue by Category" rows={summary.by_category} labelKey="category" />
          <Breakdown title="Revenue by Channel" rows={summary.by_channel} labelKey="channel" />
        </div>
      )}

      <AddSaleForm options={options} onCreated={load} />

      <SalesTable sales={sales} onDeleted={load} />
    </div>
  );
}
