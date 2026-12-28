"""Page-scoped layout for the personal Pulse dashboard."""

HOME_LAYOUT_HEAD = """
<style>
.me-workspace {
  max-width: 1440px;
  margin-inline: auto;
  display: grid;
  gap: 18px;
}
.me-dashboard-grid {
  display: grid;
  grid-template-columns: minmax(0, .9fr) minmax(0, 1.15fr);
  grid-template-areas: "duty compose";
  align-items: start;
  gap: 18px;
}
.me-dashboard-grid.has-history {
  grid-template-columns: minmax(0, .9fr) minmax(0, 1.15fr) minmax(0, 1fr);
  grid-template-areas: "duty compose history";
}
.me-duty { grid-area: duty; }
.me-melonly-compose { grid-area: compose; }
.me-melonly-history { grid-area: history; min-width: 0; }
.me-workspace .me-hero { z-index: 3; padding: 22px; }
.me-workspace .pulse-hero-grid {
  grid-template-columns: minmax(0, 1fr);
  align-items: start;
  gap: 16px;
}
.me-welcome .pulse-title { font-size: clamp(24px, 2.1vw, 32px); overflow-wrap: anywhere; }
.me-shift-clock, .me-week-summary { text-align: center; }
.me-duty .me-shift-team { margin-top: 6px; padding-top: 7px; }
.me-duty .me-shift-profiles { justify-content: center; }
.me-week-summary { margin-top: 12px; }
.me-week-summary .pulse-progress { height: 6px; margin-top: 6px; }
.me-shift-clock .value { font-size: clamp(26px, 2.4vw, 36px); }
.me-dashboard-grid .pulse-card-h { min-height: 52px; }
#melonlyFile .pulse-stat-grid { grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); }
.me-melonly-form {
  display: grid;
  grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
  align-items: start;
  gap: 12px;
}
.me-melonly-field {
  min-width: 0;
  display: grid;
  gap: 6px;
}
.me-melonly-field label { font-size: 12px; font-weight: 650; }
.me-melonly-field :is(input, select) { min-height: 42px; }
.me-melonly-field textarea { resize: vertical; }
.me-melonly-reason { grid-column: 1 / -1; }
.me-melonly-submit { grid-column: 1 / -1; justify-self: start; }
.me-melonly-suggestions {
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface2);
  overflow: hidden;
}
.me-melonly-link { color: var(--p); font-size: 12px; font-weight: 650; }
.me-melonly-link:hover { text-decoration: underline; }
.me-melonly-history #melonlyGlobal .pulse-card-b { padding-block: 4px; }
.me-recent-scroll { max-height: 31rem; overflow: auto; scrollbar-color: var(--muted) transparent; }
.me-recent-scroll:focus-visible { outline: 2px solid var(--p); outline-offset: -2px; }
.me-recent-list { margin: 0; padding: 0; list-style: none; }
.me-recent-entry {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 4px 12px;
  padding: 9px 5px 9px 0;
  overflow-wrap: anywhere;
}
.me-recent-entry + .me-recent-entry { border-top: 1px solid var(--border); }
.me-recent-title { font-size: 13px; font-weight: 750; }
.me-recent-date, .me-recent-reason { color: var(--muted); font-size: 11px; }
.me-recent-reason { grid-column: 1 / -1; margin: 0; }
.me-recent-reason:empty { display: none; }
.me-history-pages {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 11px;
}
.me-history-pages > div { display: flex; flex-wrap: wrap; gap: 5px; }
.me-week-chart {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: clamp(5px, 1.15vw, 14px);
  margin: 0;
  padding: 0;
  list-style: none;
}
.me-day { display: grid; gap: 5px; text-align: center; }
.me-day-duration, .me-day-label { color: var(--muted); font-size: 11px; }
.me-day-label { font-weight: 650; }
.me-day-track {
  display: flex;
  align-items: flex-end;
  height: 38px;
  border-radius: 6px;
  background: var(--surface2);
  overflow: hidden;
}
.me-day-track > span { width: 100%; background: linear-gradient(0deg, #911a30, var(--p3)); }
.me-day.is-today :is(.me-day-duration, .me-day-label) { color: var(--p); }
@media (max-width: 1120px) {
  .me-dashboard-grid.has-history {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-template-areas: "duty duty" "compose history";
  }
  .me-workspace .pulse-hero-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: center;
  }
}
@media (max-width: 760px) {
  .me-dashboard-grid, .me-dashboard-grid.has-history {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: "duty" "compose" "history";
  }
  .me-workspace .pulse-hero-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 500px) {
  .me-melonly-form { grid-template-columns: minmax(0, 1fr); }
  .me-melonly-submit { justify-self: stretch; }
  .me-day-duration { font-size: 9px; }
}
</style>
"""
