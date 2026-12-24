"""Page-scoped layout for the personal Pulse dashboard."""

HOME_LAYOUT_HEAD = """
<style>
.me-workspace {
  max-width: 1440px;
  margin-inline: auto;
  display: grid;
  gap: 18px;
}
.me-workspace .pulse-hero-grid {
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  align-items: center;
  gap: clamp(18px, 3vw, 48px);
}
.me-welcome .pulse-title { overflow-wrap: anywhere; }
.me-shift-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 20px;
}
.me-week-summary { flex: 1 1 142px; }
.me-week-summary .pulse-progress { height: 6px; margin-top: 6px; }
.me-workspace .me-hero { z-index: 3; }
.me-melonly-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  align-items: start;
  gap: 18px;
}
.me-melonly-grid > section:only-child { grid-column: 1 / -1; }
.me-melonly-grid .pulse-card-h { min-height: 52px; }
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
.me-melonly-history { min-width: 0; }
.me-melonly-link { color: var(--p); font-size: 12px; font-weight: 650; }
.me-melonly-link:hover { text-decoration: underline; }
.me-melonly-history #melonlyGlobal .pulse-card-b { padding-block: 4px; }
.me-recent-list { margin: 0; padding: 0; list-style: none; }
.me-recent-entry {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 4px 12px;
  padding: 10px 0;
  overflow-wrap: anywhere;
}
.me-recent-entry + .me-recent-entry { border-top: 1px solid var(--border); }
.me-recent-title { font-size: 13px; font-weight: 750; }
.me-recent-date, .me-recent-reason { color: var(--muted); font-size: 11px; }
.me-recent-reason { grid-column: 1 / -1; margin: 0; }
.me-recent-reason:empty { display: none; }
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
.me-day-track > span { width: 100%; background: linear-gradient(0deg, #9f4030, #ff947b); }
.me-day.is-today :is(.me-day-duration, .me-day-label) { color: var(--p); }
@media (max-width: 900px) {
  .me-workspace .pulse-hero-grid, .me-melonly-grid { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 500px) {
  .me-melonly-form { grid-template-columns: minmax(0, 1fr); }
  .me-melonly-submit { justify-self: stretch; }
  .me-day-duration { font-size: 9px; }
}
</style>
"""
