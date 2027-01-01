import asyncio
import os
import signal
from pathlib import Path
import discord
from pulse_command_errors import PulseCommandTree
from pulse_interactions import DEFAULT_ALLOWED_MENTIONS
import pulse_logging
from pulse_tasks import spawn as spawn_task
from discord.ext import commands
from dotenv import load_dotenv
import uvicorn

BASE_DIR = Path(__file__).resolve().parent


def prepare_process() -> None:
    """Phase 9: process setup for `python main.py` – not on import (tests import main for CustomBot).
    Before, `import main` changed the working directory, created logs/ and loaded the checkout's .env
    (real tokens and data paths) into the importing process."""
    os.chdir(BASE_DIR)
    pulse_logging.safe_console()  # emoji output must not crash on a cp1252 console

    # .env muss vor dem Import von webserver/pulse_db geladen sein, da diese
    # Module ihre Konfiguration beim Import lesen. In Docker gibt es keine .env-Datei im Container
    # (Phase 13: env_file) – load_dotenv tut dann nichts.
    load_dotenv(BASE_DIR / ".env")

    # Phase 13: PULSE_DATA_DIR is read here, after .env – pulse_paths must not be imported earlier.
    import pulse_paths
    data_problems = pulse_paths.verify_data_dir()
    if data_problems:
        for problem in data_problems:
            print(f"❌ Datenverzeichnis: {problem}")
        raise SystemExit(pulse_paths.EXIT_CONFIG)
    pulse_paths.ensure_runtime_dirs()
    if pulse_paths.configured():
        # Large temp files (backup restore staging) go to the data disk, not into RAM-backed /tmp (768 MiB limit).
        os.environ.setdefault("TMPDIR", pulse_paths.data_file("tmp"))
    pulse_logging.setup(str(pulse_paths.DATA_DIR))  # P-10: logs/pulse.log (1 MB x 3) + error ring buffer

    # O-06: before webserver is imported – a malformed SESSION_DAYS/MAX_BACKUPS would stop the import there,
    # and this message names the cause. Only names and expected ranges are printed, never values.
    from pulse_env_validation import validate_environment
    for config_warning in validate_environment():
        print(f"⚠️ Konfigurationsprüfung: {config_warning}")
        pulse_logging.get("config").warning("Konfigurationsprüfung: %s", config_warning)


def message_cache_size() -> int:
    """discord.py caches recent messages to resolve references and certain gateway
    events. On a small hosting plan, 1,000 Message objects can needlessly consume
    memory. Keep a useful cache and make the limit configurable without disabling
    any Cog or intent. Read when the bot is created (after .env is loaded)."""
    try:
        return max(100, min(1000, int(os.getenv("DISCORD_MESSAGE_CACHE_SIZE", "250"))))
    except (TypeError, ValueError):
        return 250


try:  # Audit #10: häufige Antworten für englische Nutzer übersetzen
    import pulse_i18n
    pulse_i18n.install_response_translation()
except Exception as _i18n_error:
    print(f"⚠️ Antwort-Übersetzung nicht aktiv: {_i18n_error}")


class CustomBot(commands.Bot):
    # K-08: answers every failed slash command (discord.py routes them to CommandTree.on_error).
    TREE_CLASS = PulseCommandTree

    def __init__(self):
        MESSAGE_CACHE_SIZE = message_cache_size()
        intents = discord.Intents.default()
        intents.members = True  # Rollen & Teamler erkennen
        intents.moderation = True  # Hauptserver-Banns müssen Recovery-Einwilligungen sofort sperren
        intents.presences = True
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            intents=intents,
            max_messages=MESSAGE_CACHE_SIZE,
            tree_cls=self.TREE_CLASS,
            # BOT-01: no @everyone/@here and no role pings unless a message allows them explicitly.
            # Every wanted ping already passes its own allowed_mentions (recruiting,
            # ticket ping roles, office roles, RP @everyone, social promo, send_styled) – see tests/test_interactions.py.
            allowed_mentions=DEFAULT_ALLOWED_MENTIONS,
        )
        self.pulse_message_cache_limit = MESSAGE_CACHE_SIZE
        self._pulse_web_server = None
        self._pulse_web_server_task = None
        # Startup report data (shown by the Pulse Pro cog in the alert channel).
        self.pulse_loaded_cogs = []
        self.pulse_failed_cogs = []
        self.pulse_synced_commands = None
        self._pulse_sigterm_close = None

    def _install_signal_handlers(self, loop) -> None:
        """Review Phase 9: docker stop and every deploy send SIGTERM (tini forwards it). Python has no handler for it
        and died at once – close(), cog_unload and the dashboard shutdown never ran, and the exit code 143 looked like
        a crash to scripts/pulse-crash-restart.sh. Now SIGTERM runs the normal close() once (exit 0)."""
        def on_sigterm():
            if self._pulse_sigterm_close is not None:
                return
            print("🛑 SIGTERM empfangen – Pulse wird sauber beendet.")
            self._pulse_sigterm_close = spawn_task(self.close(), name="pulse-sigterm-close", loop=loop, critical=True)
        try:
            loop.add_signal_handler(signal.SIGTERM, on_sigterm)
        except (NotImplementedError, RuntimeError, ValueError, AttributeError):
            pass  # Windows (local development): no SIGTERM from Docker

    async def setup_hook(self):
        from pulse_discord_icons import prepare_icons
        from webserver import app  # after prepare_process() loaded .env (validate_environment() ran before)

        self._install_signal_handlers(asyncio.get_running_loop())

        # WICHTIG: Bot-Instanz an die Webserver-App übergeben
        app.state.bot = self
        await prepare_icons(self)

        # Cogs aus dem Ordner /cogs laden
        if os.path.exists("./cogs"):
            for filename in os.listdir("./cogs"):
                if filename.endswith(".py") and not filename.startswith("__"):
                    try:
                        await self.load_extension(f"cogs.{filename[:-3]}")
                        self.pulse_loaded_cogs.append(filename[:-3])
                        print(f"📦 Cog geladen: {filename[:-3]}")
                    except Exception as e:
                        self.pulse_failed_cogs.append(f"{filename[:-3]}: {type(e).__name__}")
                        print(f"❌ Fehler beim Laden von {filename}: {e}")

        # Slash Commands synchronisieren
        # P-09: only when the command tree changed (or PULSE_FORCE_COMMAND_SYNC=1 / admin button).
        try:
            from pulse_command_groups import add_alias_groups
            from pulse_command_help import apply_visibility
            from pulse_command_sync import sync_commands
            missing = add_alias_groups(self.tree)  # Existing command objects move; no duplicate aliases remain.
            if missing:
                print(f"⚠️ Befehlsgruppen: nicht verfügbar oder Name belegt: {', '.join(missing)}")
            apply_visibility(self.tree)  # Root and subcommand visibility before generating the sync hash.
            result = await sync_commands(self.tree)
            self.pulse_synced_commands = result["count"]
            print(
                "📋 Globale Discord-Commands geprüft: "
                f"{result['chat_input_commands']}/100 Chat-Input · "
                f"{result['user_context_menus']}/15 User-Context · "
                f"{result['message_context_menus']}/15 Message-Context · "
                f"{result['nested_subcommands']} Subcommands."
            )
            if result["synced"]:
                print(f"🔄 {result['count']} globale Slash-Command-Wurzeln synchronisiert ({result['reason']}).")
            else:
                print(f"🔄 Slash Commands unverändert ({result['count']}) – kein Sync nötig.")
        except Exception as e:
            pulse_logging.get("discord.commands").exception(
                "Slash-Command-Synchronisierung fehlgeschlagen (%s)", type(e).__name__
            )
            print(f"❌ Slash-Command-Sync fehlgeschlagen ({type(e).__name__}): {str(e)[:700]}")

        # Pulse Ultimate Automation Engine starten
        try:
            from pulse_ultimate import start_automation
            await start_automation(self)
            print("🤖 Pulse Ultimate Automation Engine gestartet.")
        except Exception as e:
            print(f"⚠️ Pulse Ultimate Automation Engine konnte nicht gestartet werden: {e}")

        # Webserver im Hintergrund starten
        self._start_web_server(app)

    def _start_web_server(self, app):
        """Start the dashboard once. Phase 9: a second call (setup_hook again) returns the running task
        instead of a second uvicorn on the same port."""
        task = self._pulse_web_server_task
        if task is not None and not task.done():
            return task
        from pulse_env_validation import safe_int
        port = safe_int("SERVER_PORT", 25095, 1, 65535)
        # O-02: behind a reverse proxy (Caddy) the real client IP comes from X-Forwarded-For – trusted only from
        # PULSE_FORWARDED_ALLOW_IPS (default 127.0.0.1), otherwise anyone could fake it to dodge rate limits.
        config = uvicorn.Config(
            app=app, host=os.getenv("PULSE_BIND_HOST", "0.0.0.0"), port=port, log_level="info",
            proxy_headers=True, forwarded_allow_ips=os.getenv("PULSE_FORWARDED_ALLOW_IPS", "127.0.0.1"),
        )
        server = uvicorn.Server(config)
        pulse_logging.quiet_healthcheck_access_log()  # Docker's 30-s probe flooded the live log
        self._pulse_web_server = server
        self._pulse_web_server_task = spawn_task(server.serve(), name="pulse-webserver", critical=True)
        print(f"🌐 Webserver gestartet auf Port {port}")
        return self._pulse_web_server_task

    async def close(self):
        """Stop the dashboard cleanly before closing Discord's event loop."""
        # Phase 9: the automation engine (and its watchdog thread) ran on after close – stop it first.
        try:
            from pulse_ultimate import stop_automation
            await stop_automation()
        except Exception as exc:
            print(f"⚠️ Automation Engine nicht sauber beendet: {type(exc).__name__}: {exc}")

        server = self._pulse_web_server
        task = self._pulse_web_server_task
        if server is not None:
            server.should_exit = True

        if task is not None and task is not asyncio.current_task():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=8.0)
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                print(f"⚠️ Webserver-Shutdown meldet einen Fehler: {type(exc).__name__}: {exc}")

        await super().close()

    async def on_ready(self):
        print(f"✅ Bot ist online als {self.user} (ID: {self.user.id})")
        try:
            import pulse_presence  # BOT-13: the one place that sets the status
            if await pulse_presence.update(self, force=True):
                print("🎮 Discord-Status gesetzt: " + str(pulse_presence._state["text"]))
        except Exception as exc:
            print(f"⚠️ Discord Presence konnte nicht gesetzt werden: {exc}")
        from pulse_ready import first_ready
        if not first_ready(self, "warn-role-reconcile"):  # P-08: not again after every reconnect
            return
        try:
            from webserver import load_config, reconcile_warning_roles
            guild = self.get_guild(int(os.getenv("DISCORD_GUILD_ID", str(__import__("pulse_ids").GUILD_ID))))
            report = await reconcile_warning_roles(guild, load_config())
            print(
                f"🛡️ Warnrollen abgeglichen: {report['checked']} geprüft, "
                f"{report['updated']} synchron, {report['failed']} Fehler."
            )
            if report["errors"]:
                for err in report["errors"]:
                    print(f"   ⚠️ {err}")
        except Exception as exc:
            print(f"⚠️ Warnrollen-Startup-Abgleich fehlgeschlagen: {exc}")


bot: CustomBot | None = None  # created by run(); importing main creates no client (Phase 9)


def run() -> None:
    global bot
    prepare_process()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        print("❌ FEHLER: Kein DISCORD_TOKEN in der .env-Datei gefunden!")
        return
    from webserver import init_runtime
    init_runtime()  # A-04: databases, folders and session secret are created here, not on import
    bot = CustomBot()
    bot.run(token)


if __name__ == "__main__":
    run()
