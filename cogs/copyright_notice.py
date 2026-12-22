"""Administrative, idempotent publication of the BOCHUM RP copyright notice."""
from __future__ import annotations

import asyncio
import sqlite3

import discord
from discord import app_commands
from discord.ext import commands

import pulse_db
import pulse_ids


COPYRIGHT_CHANNEL_ID = pulse_ids.COPYRIGHT_NOTICE_CHANNEL_ID
COPYRIGHT_TITLE = "© COPYRIGHT-SCHUTZ | Bochum RP V1"
SETTING_PREFIX = "copyright_notice_message"


COPYRIGHT_DESCRIPTION = (
    "Der gesamte Inhalt dieses Discord-Servers unterliegt dem Schutz des geistigen Eigentums der Serverleitung von **Bochum RP V1**.\n\n"
    "Dazu zählen unter anderem:\n\n"
    "• Sämtliche Regelwerke, Texte und Anleitungen\n"
    "• Das komplette Serverkonzept und Roleplay-System\n"
    "• Strukturen, Rollenideen und Fraktionssysteme\n"
    "• Selbst entwickelte Mechaniken, Systeme und Abläufe\n"
    "• Visuelle Inhalte wie Designs, Logos, Banner und Grafiken\n"
    "• Alle weiteren individuell erstellten Inhalte\n\n"
    "Diese Inhalte wurden speziell für dieses Projekt entwickelt und sind **nicht frei zur Nutzung** verfügbar.\n\n"
    "**🚫 Untersagte Nutzung**\n\n"
    "Es ist streng untersagt, Inhalte dieses Servers ohne vorherige schriftliche Genehmigung der Serverleitung zu:\n\n"
    "• Kopieren, übernehmen oder zu veröffentlichen\n"
    "• In eigenen Projekten oder auf fremden Servern zu verwenden\n"
    "• Als Vorlage für andere Communities zu nutzen\n"
    "• Ganz oder teilweise zu reproduzieren oder zu verändern\n"
    "• Als „eigene Arbeit“ auszugeben\n\n"
    "*Dies gilt sowohl für den direkten als auch für den abgewandelten Gebrauch.*\n\n"
    "**⚖️ Rechtliche Konsequenzen**\n\n"
    "**Bochum RP V1** behält sich bei Verstößen ausdrücklich vor:\n\n"
    "• Die sofortige Entfernung von kopierten Inhalten zu verlangen\n"
    "• Betroffene Nutzer dauerhaft vom Server und allen Plattformen auszuschließen\n"
    "• Betroffene Server/Projekte bei Discord & Roblox zu melden\n"
    "• Rechtliche Schritte einzuleiten, sofern erforderlich\n\n"
    "**✨ Schutz & Zustimmung**\n\n"
    "Dieser Server stellt ein eigenständig aufgebautes Roleplay-Projekt dar. Ziel ist ein einzigartiges und faires Erlebnis, das nicht durch Nachahmung oder Diebstahl beeinträchtigt werden darf.\n\n"
    "**Automatische Zustimmung:** Mit dem **Betreten** dieses Discord-Servers erklärst du dich automatisch mit diesen Schutzbestimmungen einverstanden."
)


def build_copyright_embed() -> discord.Embed:
    """Build the complete notice in one comfortably limit-safe red embed."""
    embed = discord.Embed(
        title=COPYRIGHT_TITLE,
        description=COPYRIGHT_DESCRIPTION,
        color=discord.Colour(0xE53935),
    )
    embed.set_footer(text="© BOCHUM RP | V1")
    return embed


def _is_notice_message(message, bot_user_id: int) -> bool:
    if getattr(getattr(message, "author", None), "id", None) != int(bot_user_id):
        return False
    return any(getattr(embed, "title", None) == COPYRIGHT_TITLE for embed in (getattr(message, "embeds", []) or []))


class CopyrightNoticeCog(commands.Cog):
    """Only an administrator-triggered setup command can create or update the channel post."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._publish_locks: dict[int, asyncio.Lock] = {}

    async def ensure_notice(self, guild: discord.Guild, channel: discord.TextChannel):
        """Serialize publication per guild so simultaneous setup commands cannot duplicate the post."""
        lock = self._publish_locks.setdefault(int(guild.id), asyncio.Lock())
        async with lock:
            return await self._ensure_notice_locked(guild, channel)

    async def _ensure_notice_locked(self, guild: discord.Guild, channel: discord.TextChannel):
        """Edit the stored/matching bot message, or create one after a successful history scan."""
        bot_user_id = int(self.bot.user.id)
        setting_key = f"{SETTING_PREFIX}:{guild.id}"
        stored = pulse_db.get_setting(setting_key, {})
        message = None

        if isinstance(stored, dict) and int(stored.get("channel_id") or 0) == int(channel.id):
            message_id = int(stored.get("message_id") or 0)
            if message_id:
                try:
                    candidate = await channel.fetch_message(message_id)
                except discord.NotFound:
                    candidate = None
                except (discord.Forbidden, discord.HTTPException) as exc:
                    raise RuntimeError(
                        f"Die gespeicherte Copyright-Nachricht kann nicht geprüft werden ({type(exc).__name__})."
                    ) from exc
                if candidate is not None and _is_notice_message(candidate, bot_user_id):
                    message = candidate

        # Recover an earlier post if storage was written before the previous process stopped
        # or if the setting was absent. Only the bot's own marked message may be edited.
        if message is None:
            try:
                async for candidate in channel.history(limit=100):
                    if _is_notice_message(candidate, bot_user_id):
                        message = candidate
                        break
            except (discord.Forbidden, discord.HTTPException) as exc:
                raise RuntimeError(
                    f"Der Nachrichtenverlauf in {channel.mention} kann nicht geprüft werden ({type(exc).__name__}); "
                    "zum Schutz vor Duplikaten wurde nichts veröffentlicht."
                ) from exc

        embed = build_copyright_embed()
        if message is not None:
            await message.edit(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            action = "aktualisiert"
        else:
            message = await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            action = "veröffentlicht"

        pulse_db.set_setting(
            setting_key,
            {"channel_id": int(channel.id), "message_id": int(message.id)},
        )
        return message, action

    @app_commands.command(
        name="copyright_setup",
        description="[Admin] Veröffentlicht oder aktualisiert den Copyright-Hinweis.",
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def copyright_setup(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Dieser Befehl ist nur auf dem Server verfügbar.",
                ephemeral=True,
            )
            return

        channel = interaction.guild.get_channel(COPYRIGHT_CHANNEL_ID)
        if channel is None:
            try:
                channel = await interaction.guild.fetch_channel(COPYRIGHT_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                await interaction.response.send_message(
                    f"❌ Der Copyright-Zielkanal konnte nicht geladen werden ({type(exc).__name__}).",
                    ephemeral=True,
                )
                return
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                "❌ Der konfigurierte Copyright-Zielkanal ist kein Textkanal.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            message, action = await self.ensure_notice(interaction.guild, channel)
        except (discord.Forbidden, discord.HTTPException, RuntimeError, sqlite3.Error) as exc:
            await interaction.followup.send(
                f"❌ Der Copyright-Hinweis konnte nicht sicher veröffentlicht werden: {exc}",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"✅ Der Copyright-Hinweis wurde {action}: {channel.mention} · "
            f"[Nachricht öffnen]({message.jump_url})",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(CopyrightNoticeCog(bot))
