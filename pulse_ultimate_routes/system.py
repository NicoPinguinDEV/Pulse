"""System routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/system", response_class=ultimate.HTMLResponse)
    async def ultimate_system(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        import webserver
        checks = []
        guild = ctx.guild
        checks.append(("🟢", "Discord", "verbunden" if guild else "nicht verfügbar"))
        pulse_db_ok = False
        try:
            with ultimate.db.connect() as pulse_conn:
                pulse_conn.execute("SELECT 1").fetchone()
            pulse_db_ok = True
        except Exception:
            pulse_db_ok = False
        checks.append(("🟢" if pulse_db_ok else "🔴", "Pulse DB", "SQLite erreichbar" if pulse_db_ok else "Datenbankfehler"))
        checks.append(("🟢" if webserver.CLIENT_ID and webserver.CLIENT_SECRET else "🟡", "OAuth", "konfiguriert" if webserver.CLIENT_ID and webserver.CLIENT_SECRET else "prüfen"))
        bot_member = guild.me if guild else None
        manage_roles_ok = bool(bot_member and bot_member.guild_permissions.manage_roles)
        checks.append(("🟢" if manage_roles_ok else "🔴", "Manage Roles", "bereit" if manage_roles_ok else "fehlt"))
        try:
            wh = webserver.warning_role_health(guild, webserver.load_config())
            checks.append(("🟢" if all(x["ok"] for x in wh) else "🔴", "Warnrollen", f"{sum(x['ok'] for x in wh)}/5 bereit"))
        except Exception:
            checks.append(("🟡", "Warnrollen", "nicht prüfbar"))
        body = "<div class='grid g2'>" + "".join(ultimate.card(f"<div class=row><b>{ultimate.esc(n)}</b><span>{i} {ultimate.esc(d)}</span></div>") for i,n,d in checks) + "</div>"
        body += ultimate.card("<h3>🛰 Live-Systemmonitor</h3><div id='pulse-monitor' class='tiny'>Systemdaten werden geladen …</div><div class='tiny' style='margin-top:8px'>Aktualisierung alle 15 Sekunden · nur für berechtigte Führungskräfte</div>")
        body += ultimate.card(f"<h3>🎨 Branding</h3><form method='post' action='/ultimate/system/branding' class='form'><input class='input' name='name' value='{ultimate.esc((ultimate.setting('branding',{}) or {}).get('name','Pulse TeamOS'))}'><input class='input' name='accent' value='{ultimate.esc((ultimate.setting('branding',{}) or {}).get('accent','#B94732'))}'><input class='input span2' name='logo_url' value='{ultimate.esc((ultimate.setting('branding',{}) or {}).get('logo_url',''))}' placeholder='Logo URL'><button class='btn primary span2'>Branding speichern</button></form>")
        body += ultimate.card("<h3>🔑 API-Zugriff</h3><form method='post' action='/ultimate/system/api-key' class='form'><input class='input span2' name='name' placeholder='z.B. Mobile App / externe Website' required><input type='hidden' name='scopes_sent' value='1'>" + "".join(f"<label class='tiny'><input type='checkbox' name='scopes' value='{k}' checked> {ultimate.esc(v)}</label>" for k, v in ultimate.API_SCOPES.items()) + "<select class='select span2' name='expires_days' aria-label='Gültigkeit'><option value='30'>30 Tage gültig</option><option value='90'>90 Tage gültig</option><option value='365' selected>1 Jahr gültig</option><option value='0'>unbefristet</option></select><button class='btn primary span2'>API-Key erstellen</button></form><div class='tiny' style='margin-top:8px'>Die v2-Endpunkte nutzen den Header X-Pulse-API-Key. Schlüssel werden nur einmal angezeigt.</div><div style='margin-top:8px'><a class='btn' href='/ultimate/system/api-keys'>🔑 Schlüssel verwalten</a></div>")
        body += ultimate.card("<h3>🛡 Sicherheitsmaßnahmen</h3><div class='tiny'>Rate Limits, signierte Sessions, Sicherheitsheader, Warnrollen-Healthcheck, Audit-Logs, Backups und Health-Endpunkt sind aktiv.</div>")
        return ultimate.page(ctx, "system", "System & Branding", "Diagnose, Feature Flags und visuelle Serveranpassungen.", body, """
async function loadPulseMonitor() {
  const out = document.getElementById('pulse-monitor');
  if (!out) return;
  try {
    const response = await fetch('/ultimate/api/monitor', {cache: 'no-store', headers: {'Accept': 'application/json'}});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const d = await response.json();
    const ok = v => v ? '🟢 OK' : '🔴 Störung';
    const mb = v => (Number(v || 0)).toLocaleString('de-DE') + ' MB';
    const rows = [
      ['Zeitpunkt', d.timestamp || '—'],
      ['Bot / Discord', ok(d.discord_ready)],
      ['Pulse TeamOS DB', ok(d.ultimate_db_ok)],
      ['Datenbank-Kern', ok(d.pulse_db_ok)],
      ['RAM des Pulse-Prozesses', d.process_rss_mb == null ? 'Nicht verfügbar' : Number(d.process_rss_mb).toLocaleString('de-DE') + ' MB'],
      ['RAM-Spitzenwert seit Prozessstart', d.process_peak_rss_mb == null ? 'Nicht verfügbar' : Number(d.process_peak_rss_mb).toLocaleString('de-DE') + ' MB'],
      ['RAM-Schutz', !d.ram_guard ? 'Nicht verfügbar' : Number(d.ram_guard.level || 0) >= 3 ? '🔴 Notfallreserve (' + Number(d.ram_guard.emergency_mb || 470) + ' MB)' : Number(d.ram_guard.level || 0) >= 2 ? '🟠 Kritisch (' + Number(d.ram_guard.critical_mb || 420) + ' MB)' : Number(d.ram_guard.level || 0) >= 1 ? '🟡 Warnung (' + Number(d.ram_guard.warn_mb || 350) + ' MB)' : '🟢 Normal (unter ' + Number(d.ram_guard.warn_mb || 350) + ' MB)'],
      ['RAM-Trend', !d.ram_trend || d.ram_trend.growth_mb == null ? 'Sammle Messwerte' : (Number(d.ram_trend.growth_mb) >= 0 ? '+' : '') + Number(d.ram_trend.growth_mb).toLocaleString('de-DE') + ' MB / ' + Number(d.ram_trend.window_minutes || 0).toLocaleString('de-DE') + ' Min.'],
      ['Discord-Nachrichten-Cache', String(d.discord_cached_messages || 0) + ' / ' + String(d.discord_message_cache_limit || 'unbegrenzt')],
      ['Datenträger frei', mb(d.disk_free_mb)],
      ['Datenträger belegt', (Number(d.disk_used_percent || 0)).toFixed(1) + '%'],
      ['Letztes Backup', d.backup_last || 'Kein Backup gefunden'],
      ['Backups vorhanden', String(d.backup_count || 0)],
      ['Aktive Automationen', String(d.automations_enabled || 0)],
      ['Automationsfehler / 24 h', String(d.automation_failures_24h || 0)],
      ['KI-Moderation', d.ai_moderation && d.ai_moderation.enabled ? 'Aktiv' : 'Deaktiviert / nicht konfiguriert'],
      ['KI-Prüfwarteschlange', String((d.ai_moderation && d.ai_moderation.queue) || 0) + ' / ' + String((d.ai_moderation && d.ai_moderation.queue_max) || '—')],
      ['KI-Nachrichten wegen API-Limit verworfen', String((d.ai_moderation && d.ai_moderation.paused_queue_drops) || 0)],
      ['KI-Warteschlangenverluste', String((d.ai_moderation && d.ai_moderation.queue_drops) || 0)],
      ['KI-Moderationspause', String((d.ai_moderation && d.ai_moderation.paused_seconds) || 0) + ' s'],
      ['KI-Support-Verläufe im RAM', String((d.ai_support && d.ai_support.history_count) || 0) + ' / 200'],
      ['KI-Support-Nutzer im Cache', String((d.ai_support && d.ai_support.tracked_users) || 0) + ' / 500'],
      ['KI-Support-API-Pause', String((d.ai_support && d.ai_support.paused_seconds) || 0) + ' s'],
      ['WebSocket-Latenz', d.discord_latency_ms == null ? 'Nicht verfügbar' : Number(d.discord_latency_ms).toFixed(0) + ' ms'],
      ['Pulse-Version', d.version || 'unbekannt'],
      ['Python', d.python || 'unbekannt']
    ];
    out.innerHTML = rows.map(([k, v]) => '<div class="row"><b>' + k + '</b><span>' + String(v) + '</span></div>').join('');
  } catch (e) {
    out.textContent = 'Live-Diagnose aktuell nicht erreichbar. Bitte Berechtigung, Bot-Status und Serverlogs prüfen.';
  }
}
loadPulseMonitor();
window.setInterval(loadPulseMonitor, 15000);
""")

    preserve_endpoint_names((ultimate_system,), "pulse_ultimate")
