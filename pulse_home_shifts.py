"""Compact, interactive team shift profiles for the personal dashboard."""

from pulse_home_utils import format_hm


def active_shift_profiles(ws, ctx, active):
    role_ids = ctx.config.get("team_role_ids") or []
    team_role_ids = {int(value) for value in role_ids if str(value).isdigit()}
    uid = str(ctx.user["id"])
    members = []
    for staff in getattr(ctx.guild, "members", ()):
        shift = active.get(str(staff.id))
        if staff.bot or str(staff.id) == uid or not shift or shift.get("status") not in {"online", "break"}:
            continue
        if any(role.id in team_role_ids for role in staff.roles):
            members.append((staff, shift))
    members.sort(key=lambda item: (item[1]["status"] == "break", item[0].display_name.casefold()))

    e = ws.esc
    is_admin = ctx.perms.get("is_admin")
    can_promote = ctx.perms.get("can_promote")
    actor_rank = ws.team_rank(ctx.member, role_ids) if can_promote and not is_admin else None
    profiles = []
    for staff, shift in members:
        name = e(staff.display_name)
        online = shift["status"] == "online"
        state = "Im Dienst" if online else "Pause"
        elapsed = ws.shift_elapsed(shift)
        panel_id = f"meShiftProfile{staff.id}"
        end_form = ""
        if is_admin or (actor_rank is not None and actor_rank > ws.team_rank(staff, role_ids)):
            expected_shift = ws.shift_event_id(staff.id, shift.get("started_at_iso"))
            end_form = (
                f'<form action="/shift/admin-end" method="post" class="mt-2" '
                f'data-confirm="Schicht von {name} wirklich beenden?">'
                f'<input type="hidden" name="target_user_id" value="{staff.id}">'
                '<input type="hidden" name="return_to" value="/me">'
                f'<input type="hidden" name="expected_shift" value="{e(expected_shift)}">'
                '<button type="submit" class="pulse-btn bad">Schicht beenden</button></form>'
            )
        profiles.append(
            '<div class="me-shift-profile">'
            f'<button type="button" class="me-shift-avatar" aria-label="Schicht von {name}" '
            f'aria-expanded="false" aria-controls="{panel_id}">'
            f'<img src="{e(staff.display_avatar.url)}" alt="" width="28" height="28">'
            f'<span class="me-shift-dot {"is-paused" if not online else ""}" aria-hidden="true"></span></button>'
            f'<div id="{panel_id}" class="me-shift-detail" hidden>'
            f'<a class="me-shift-name" href="/member/{staff.id}">{name}</a><div class="pulse-row-meta">{state}</div>'
            '<div class="mt-1">Schichtdauer '
            f'<strong class="pulse-time" data-me-shift-seconds="{int(elapsed)}" data-running="{int(online)}">'
            f'{format_hm(elapsed)}</strong></div>{end_form}</div></div>'
        )

    content = "".join(profiles) or '<span class="label">Keine weiteren aktiven Schichten</span>'
    return (
        '<div class="me-shift-team" role="group" aria-label="Aktive Schichten im Team">'
        f'<div class="me-shift-profiles">{content}</div></div>'
    )


HOME_SHIFT_HEAD = """
<style>
.me-columns { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.me-hero { overflow: visible; }
.me-hero::after { display: none; }
.me-shift-team { margin-top: 10px; padding-top: 9px; border-top: 1px solid rgba(255,255,255,.15); }
.me-shift-profiles { display: flex; flex-wrap: wrap; gap: 7px; position: relative; }
.me-shift-avatar {
  position: relative; width: 32px; height: 32px; padding: 1px;
  border: 1px solid rgba(255,255,255,.35); border-radius: 50%; background: #20232a;
}
.me-shift-avatar img { width: 28px; height: 28px; border-radius: 50%; object-fit: cover; }
.me-shift-avatar:hover, .me-shift-avatar:focus-visible, .me-shift-avatar[aria-expanded="true"] { border-color: #ff947b; }
.me-shift-dot {
  position: absolute; right: -1px; bottom: -1px; width: 10px; height: 10px;
  border: 2px solid #20232a; background: #66d9a1; border-radius: 50%;
}
.me-shift-dot.is-paused { background: #ffcb68; }
.me-shift-detail {
  position: absolute; z-index: 4; width: min(216px, 100%);
  top: var(--me-shift-top);
  left: clamp(0px, var(--me-shift-left), max(0px, calc(100% - 216px)));
  padding: 12px; border: 1px solid var(--border); border-radius: 12px;
  background: var(--surface); color: var(--text); box-shadow: 0 10px 24px rgba(0,0,0,.25);
  font-size: 12px; overflow-wrap: anywhere;
}
.me-shift-name { font-weight: 750; }
.me-shift-name:hover { text-decoration: underline; }
.me-shift-detail[hidden] { display: none; }
@media (max-width: 800px) { .me-columns { grid-template-columns: minmax(0, 1fr); } }
</style>
<script>
document.addEventListener("DOMContentLoaded", () => {
  const timers = [...document.querySelectorAll("[data-me-shift-seconds]")];
  const started = Date.now();
  function tick() {
    const delta = Math.floor((Date.now() - started) / 1000);
    for (const timer of timers) {
      const seconds = Number(timer.dataset.meShiftSeconds) + (timer.dataset.running === "1" ? delta : 0);
      timer.textContent = Math.floor(seconds / 3600) + "h " + String(Math.floor(seconds / 60) % 60).padStart(2, "0") + "m";
    }
  }
  tick();
  if (timers.some(timer => timer.dataset.running === "1")) setInterval(tick, 15000);

  const roster = document.querySelector(".me-shift-profiles");
  if (!roster) return;
  let current = null;
  let pinned = false;
  let closeTimer;
  function show(profile, pin = false) {
    clearTimeout(closeTimer);
    if (current) {
      current.firstElementChild.setAttribute("aria-expanded", "false");
      current.lastElementChild.hidden = true;
    }
    current = profile;
    pinned = Boolean(profile && pin);
    if (current) {
      current.firstElementChild.setAttribute("aria-expanded", "true");
      const detail = current.lastElementChild;
      detail.style.setProperty("--me-shift-top", (current.offsetTop + current.offsetHeight) + "px");
      detail.style.setProperty("--me-shift-left", current.offsetLeft + "px");
      detail.hidden = false;
    }
  }
  for (const profile of roster.querySelectorAll(".me-shift-profile")) {
    const button = profile.firstElementChild;
    profile.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse" && !pinned) show(profile);
    });
    profile.addEventListener("pointerleave", event => {
      if (event.pointerType !== "mouse" || pinned || current !== profile) return;
      closeTimer = setTimeout(() => {
        if (!profile.contains(document.activeElement)) show(null);
      }, 200);
    });
    button.addEventListener("click", () => {
      show(pinned && current === profile ? null : profile, true);
    });
  }
  roster.addEventListener("focusout", event => {
    if (current?.contains(event.target) && !current.contains(event.relatedTarget)) show(null);
  });
  document.addEventListener("click", event => {
    if (current && !roster.contains(event.target)) show(null);
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape" || !current) return;
    if (current.contains(document.activeElement)) current.firstElementChild.focus();
    show(null);
  });
});
</script>
"""
