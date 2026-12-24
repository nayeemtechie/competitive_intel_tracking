/* Pure client-side filters; no private data or provider requests. */
(function(root) {
  function sourceAllowed(value) {
    try { const u = new URL(value); return u.protocol === "https:" && !!u.hostname && !u.username && !u.password; } catch { return false; }
  }
  function approvedUpdates(rows) {
    return rows.filter(x => x && x.status === "approved" && sourceAllowed(x.source_url)
      && /^\d{4}-\d{2}-\d{2}$/.test(x.published_at || ""));
  }
  const priorities = {lead: 0, notable: 1, brief: 2};
  const rank = x => priorities[x.priority] ?? 1;
  // Monday of the item's week, as YYYY-MM-DD.
  function weekStart(day) {
    const d = new Date(day + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() - (d.getUTCDay() + 6) % 7);
    return d.toISOString().slice(0, 10);
  }
  function filterUpdates(rows, filters = {}) {
    const query = (filters.query || "").trim().toLowerCase();
    return approvedUpdates(rows).filter(x =>
      (!filters.company || x.company === filters.company) &&
      (!filters.segment || x.segment === filters.segment) &&
      (!filters.topic || (x.technology_topics || []).includes(filters.topic)) &&
      (!filters.from || x.published_at >= filters.from) &&
      (!filters.to || x.published_at <= filters.to) &&
      (!query || [x.title,x.company,x.summary,x.why_it_matters || "",...(x.technology_topics || [])].join(" ").toLowerCase().includes(query))
    ).sort((a,b) => weekStart(b.published_at).localeCompare(weekStart(a.published_at)) || rank(a) - rank(b) ||
      b.published_at.localeCompare(a.published_at) || a.title.localeCompare(b.title));
  }
  function summarize(vendors, rows) {
    const approved = filterUpdates(rows);
    const segments = [...new Set(vendors.flatMap(v => v.segments))];
    return {
      organizations: new Set(vendors.map(v => v.name)).size,
      segments: segments.length,
      findings: approved.length,
      active: new Set(approved.map(x => x.company)).size,
      latest: approved.map(x => x.published_at).sort().at(-1) || null,
      groups: segments.map(segment => ({
        segment,
        organizations: new Set(vendors.filter(v => v.segments.includes(segment)).map(v => v.name)).size,
        findings: approved.filter(x => x.segment === segment).length
      }))
    };
  }
  const api = {approvedUpdates, filterUpdates, summarize, sourceAllowed, weekStart};
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.IntelligenceFilters = api;
})(typeof globalThis === "object" ? globalThis : this);
