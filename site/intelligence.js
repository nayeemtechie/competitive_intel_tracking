/* Pure client-side filters; no private data or provider requests. */
(function(root) {
  function sourceAllowed(value) {
    try { const u = new URL(value); return u.protocol === "https:" && !!u.hostname && !u.username && !u.password; } catch { return false; }
  }
  function approvedUpdates(rows) {
    return rows.filter(x => x && x.status === "approved" && sourceAllowed(x.source_url)
      && /^\d{4}-\d{2}-\d{2}$/.test(x.published_at || ""));
  }
  function filterUpdates(rows, filters = {}) {
    const query = (filters.query || "").trim().toLowerCase();
    return approvedUpdates(rows).filter(x =>
      (!filters.company || x.company === filters.company) &&
      (!filters.segment || x.segment === filters.segment) &&
      (!filters.topic || (x.technology_topics || []).includes(filters.topic)) &&
      (!filters.from || x.published_at >= filters.from) &&
      (!filters.to || x.published_at <= filters.to) &&
      (!query || [x.title,x.company,x.summary,...(x.technology_topics || [])].join(" ").toLowerCase().includes(query))
    ).sort((a,b) => b.published_at.localeCompare(a.published_at) || a.title.localeCompare(b.title));
  }
  const api = {approvedUpdates, filterUpdates};
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.IntelligenceFilters = api;
})(typeof globalThis === "object" ? globalThis : this);
