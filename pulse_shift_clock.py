"""Server-rendered shift clocks with a shared browser timebase."""

from pulse_shift_utils import format_shift_duration


def shift_clock(ws, shift, now, css_class, element_id=None, tag="span"):
    elapsed = ws.shift_elapsed_precise(shift, now) if shift else 0
    attributes = f'class="{css_class}"'
    if element_id:
        attributes += f' id="{element_id}"'
    if shift and shift.get("status") == "online":
        zero_ms = (now.timestamp() - elapsed) * 1000
        attributes += f' data-shift-clock-zero="{zero_ms:.3f}"'
    return f"<{tag} {attributes}>{format_shift_duration(elapsed)}</{tag}>"


def shift_clock_head(now):
    # Anchor the render-time server clock to the response arrival. Browser clock
    # changes and delayed callbacks cannot accumulate errors in the display.
    return _SCRIPT.replace("__SERVER_MS__", f"{now.timestamp() * 1000:.3f}")


_SCRIPT = """<script>
document.addEventListener("DOMContentLoaded", () => {
  const responseStart = performance.getEntriesByType("navigation")[0]?.responseStart || 0;
  const serverOffset = __SERVER_MS__ - responseStart;
  let timeout;
  function tick() {
    clearTimeout(timeout);
    if (document.hidden) return;
    const now = serverOffset + performance.now();
    let next = Infinity;
    for (const clock of document.querySelectorAll("[data-shift-clock-zero]")) {
      const elapsed = Math.max(0, now - Number(clock.dataset.shiftClockZero));
      const seconds = Math.floor(elapsed / 1000);
      const minutes = String(Math.floor(seconds / 60) % 60).padStart(2, "0");
      const remainder = String(seconds % 60).padStart(2, "0");
      const label = Math.floor(seconds / 3600) + "h " + minutes + "m " + remainder + "s";
      if (clock.textContent !== label) clock.textContent = label;
      next = Math.min(next, 1000 - elapsed % 1000);
    }
    if (next < Infinity) timeout = setTimeout(tick, Math.ceil(next));
  }
  document.addEventListener("visibilitychange", tick);
  document.addEventListener("pulse:live-updated", tick);
  window.addEventListener("pageshow", tick);
  tick();
});
</script>"""
