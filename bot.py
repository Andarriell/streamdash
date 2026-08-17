"""
Bot Twitch Andarriell — version complète.

Commandes viewers (lecture seule) :
  !run       → affiche la progression du jeu en cours
  !objectif  → affiche l'avancement des sous-objectifs
  !boss      → affiche le boss en cours (Bloodborne)
  !step      → affiche l'étape en cours (tout jeu avec progression par étapes)
  !succes    → affiche les succès Steam (DQ3)
  !progress  → affiche la progression complète (Darksiders)
  !carriere  → affiche les stats globales de carrière
  !legacy    → affiche l'historique des runs terminés
  !roadmap   → affiche les jeux prévus

Commandes mod/broadcaster uniquement (modification) :
  !death       → incrémente le compteur de morts
  !deathreset  → remet le compteur de morts à zéro
  !norage      → ajoute 10 minutes au timer (viewers aussi)
  !timerreset  → remet le timer à zéro
  !addboss     → incrémente le compteur de boss (Bloodborne)
  !addsuccess / !addartefact / !addlife / !addwrath → collectibles (Darksiders)
  !finishrun   → enregistre le run en cours dans le legacy

Lancement :
  python bot.py
"""

import asyncio
import logging
import time
from twitchio.ext import commands

import config
from modules.timer_manager import TimerManager
from modules.death_counter import DeathCounter
from modules.game_manager import game_lock, get_current_game, load_game, save_game
from modules.run_formatter import compute_step_progress, compute_steam_progress, format_objectifs, format_run
from modules.career_manager import (
    get_career, get_legacy, get_roadmap, save_career, career_lock,
    format_carriere, format_legacy, format_roadmap,
    add_run, is_valid_date,
)

logger = logging.getLogger(__name__)


def _is_mod(ctx: commands.Context) -> bool:
    """Retourne True si l'auteur est broadcaster ou modérateur."""
    return ctx.author.is_mod or ctx.author.name.lower() == ctx.channel.name.lower()


def _log_mod_action(ctx: commands.Context, action: str):
    """Log qui a utilisé quelle commande de modification."""
    role = "broadcaster" if ctx.author.name.lower() == ctx.channel.name.lower() else "mod"
    logger.info(f"🔧 {action} — par {ctx.author.name} ({role})")


GAME_QUERY_TTL = 30  # secondes entre deux interrogations de l'API Twitch (évite le rate-limit si !run est spammé)


class StreamBot(commands.Bot):
    def __init__(self):
        super().__init__(
            token=config.TWITCH_TOKEN,
            prefix="!",
            nick=config.TWITCH_NICK,
            initial_channels=[config.TWITCH_CHANNEL],
        )
        self.timer = TimerManager()
        self.deaths = DeathCounter()

        # Cache du jeu en cours (mis à jour par !run)
        self._current_game_data = None
        self._current_game_file = None
        self._current_game_name = None
        self._game_query_time = 0.0  # dernier appel réel à l'API Twitch (time.monotonic())

    async def event_ready(self):
        logger.info(f"✅ Bot connecté en tant que {self.nick} sur #{config.TWITCH_CHANNEL}")
        self.timer.resume_if_needed()
        # Charge le jeu en cours au démarrage
        await self._refresh_game()

    async def event_message(self, message):
        if message.echo:
            return
        await self.handle_commands(message)

    async def event_command_error(self, ctx: commands.Context, error: Exception):
        original = getattr(error, "original", error)
        if isinstance(original, TimeoutError):
            logger.warning(f"⚠️ Verrou occupé lors de !{ctx.command.name} : {original}")
            await ctx.send(f"❌ @{ctx.author.name} Fichier momentanément verrouillé, réessaie dans quelques secondes.")
            return
        logger.error(f"⚠️ Erreur non gérée dans !{ctx.command.name} : {original!r}", exc_info=original)
        await ctx.send(f"❌ @{ctx.author.name} Une erreur est survenue, réessaie plus tard.")

    # ─── Helpers internes ────────────────────────────────────────────────────

    async def _refresh_game(self):
        """Met à jour le jeu en cache. N'interroge l'API Twitch que si le dernier
        appel date de plus de GAME_QUERY_TTL secondes ; le JSON du jeu, lui, est
        toujours relu pour rester synchronisé avec les modifications faites côté
        dashboard entre-temps."""
        now = time.monotonic()
        if not self._current_game_file or now - self._game_query_time >= GAME_QUERY_TTL:
            name, data, filename = await get_current_game(
                config.TWITCH_CLIENT_ID,
                config.TWITCH_TOKEN,
                config.TWITCH_CHANNEL
            )
            self._game_query_time = now
            self._current_game_name = name
            self._current_game_data = data
            self._current_game_file = filename
            if name:
                logger.info(f"🎮 Jeu en cours chargé : {name}")
        else:
            self._current_game_data = load_game(self._current_game_file)

    def _module_active(self, module: str) -> bool:
        """Vérifie si un module est actif pour le jeu en cours."""
        if not self._current_game_data:
            return False
        return self._current_game_data.get("modules", {}).get(module, False)

    def _game_type(self) -> str | None:
        if not self._current_game_data:
            return None
        return self._current_game_data.get("type")

    def _get_collectible(self, key: str) -> dict | None:
        """Renvoie une entrée de collectibles (ex. 'boss', 'artefacts'),
        ou None si absente — évite un KeyError si le JSON est incomplet."""
        if not self._current_game_data:
            return None
        return self._current_game_data.get("collectibles", {}).get(key)

    async def _increment_collectible(self, ctx: commands.Context, key: str, game_type: str, display_name: str):
        """Incrémente (clampé au total) une entrée de collectibles et répond dans
        le chat. Partagé par !addboss, !addsuccess, !addartefact, !addlife et
        !addwrath, qui ne diffèrent que par la clé et le jeu ciblé."""
        if not _is_mod(ctx):
            await ctx.send(f"❌ @{ctx.author.name} Cette commande est réservée aux modérateurs.")
            return
        if self._game_type() != game_type or not self._module_active("collectibles"):
            await ctx.send(f"❌ Commande disponible uniquement sur {display_name}.")
            return
        with game_lock(self._current_game_file):
            self._current_game_data = load_game(self._current_game_file)
            c = self._get_collectible(key)
            if c is None:
                await ctx.send(f"❌ Données '{key}' manquantes dans le JSON du jeu.")
                return
            c["current"] = min(c.get("current", 0) + 1, c.get("total", 0))
            save_game(self._current_game_file, self._current_game_data)
        _log_mod_action(ctx, f"!add{key} → {c['current']}/{c['total']}")
        await ctx.send(f"{c.get('icon', '')} {c.get('label', key)} : {c['current']}/{c['total']}")

    # ─── Commandes universelles ───────────────────────────────────────────────

    @commands.command(name="run")
    async def run_cmd(self, ctx: commands.Context):
        """Affiche la progression complète du jeu en cours."""
        await self._refresh_game()
        msg = format_run(self._current_game_data, self.deaths.count)
        await ctx.send(msg)

    @commands.command(name="objectif")
    async def objectif_cmd(self, ctx: commands.Context):
        if not self._current_game_data:
            await ctx.send("❌ Aucun jeu reconnu en cours.")
            return
        objectifs = format_objectifs(self._current_game_data.get("objectifs", []))
        game = self._current_game_data.get("game", "?")
        await ctx.send(f"🎯 Objectifs sur {game} : {objectifs}")

    @commands.command(name="death")
    async def death_cmd(self, ctx: commands.Context):
        if not _is_mod(ctx):
            await ctx.send(f"❌ @{ctx.author.name} Cette commande est réservée aux modérateurs.")
            return
        count = self.deaths.increment()
        _log_mod_action(ctx, f"!death → count={count}")
        await ctx.send(f"💀 Death Count mis à jour : {count}")

    @commands.command(name="deathreset")
    async def deathreset_cmd(self, ctx: commands.Context):
        if not _is_mod(ctx):
            await ctx.send(f"❌ @{ctx.author.name} Cette commande est réservée aux modérateurs.")
            return
        self.deaths.reset()
        _log_mod_action(ctx, "!deathreset → count=0")
        await ctx.send("💀 Death Count remis à zéro.")

    @commands.command(name="norage")
    async def norage_cmd(self, ctx: commands.Context):
        self.timer.add_time(config.NORAGE_BONUS_SECONDS)
        minutes_left = self.timer.remaining_seconds // 60
        await ctx.send(f"⏳ @{ctx.author.name} a prolongé le timer ! Temps restant : {minutes_left} min")

    @commands.command(name="timerreset")
    async def timerreset_cmd(self, ctx: commands.Context):
        if not _is_mod(ctx):
            await ctx.send(f"❌ @{ctx.author.name} Cette commande est réservée aux modérateurs.")
            return
        self.timer.reset()
        _log_mod_action(ctx, "!timerreset → 00:00")
        await ctx.send("⏳ Timer remis à zéro.")

    # ─── Commandes Bloodborne ─────────────────────────────────────────────────

    @commands.command(name="boss")
    async def boss_cmd(self, ctx: commands.Context):
        if self._game_type() != "bloodborne" or not self._module_active("collectibles"):
            await ctx.send("❌ Commande disponible uniquement sur Bloodborne.")
            return
        boss = self._get_collectible("boss")
        if boss is None:
            await ctx.send("❌ Données de boss manquantes dans le JSON du jeu.")
            return
        await ctx.send(
            f"👹 Boss : {boss.get('current', 0)}/{boss.get('total', 0)} | "
            f"Prochain boss : {boss.get('current_name', '?')}"
        )

    @commands.command(name="addboss")
    async def addboss_cmd(self, ctx: commands.Context):
        await self._increment_collectible(ctx, "boss", "bloodborne", "Bloodborne")

    # ─── Commande !step (progression par étapes, générique à tout jeu) ───────

    @commands.command(name="step")
    async def step_cmd(self, ctx: commands.Context):
        if not self._module_active("steps"):
            await ctx.send("❌ Aucune progression par étapes disponible pour ce jeu.")
            return
        info = compute_step_progress(self._current_game_data)

        if info["finished"]:
            await ctx.send("🏁 Run terminé !")
        elif info["step_type"] == "boss":
            await ctx.send(
                f"👹 Boss actuel : {info['boss_name']} | "
                f"📍 {info['step_name']} | 📊 {info['progress']}%"
            )
        elif info["step_type"] == "ending":
            await ctx.send("🏁 Fin du jeu en cours !")
        else:
            await ctx.send(
                f"📍 Zone : {info['step_name']} | 📊 Progression : {info['progress']}%"
            )

    # ─── Commandes Dragon Quest III ──────────────────────────────────────────

    @commands.command(name="succes")
    async def succes_cmd(self, ctx: commands.Context):
        if self._game_type() != "dragon_quest":
            await ctx.send("❌ Commande disponible uniquement sur Dragon Quest III.")
            return
        info = compute_steam_progress(self._current_game_data)
        await ctx.send(f"🏆 Dragon Quest III — Succès : {info['done']}/{info['total']} ({info['pct']}%)")

    # ─── Commandes Darksiders ─────────────────────────────────────────────────

    @commands.command(name="progress")
    async def progress_cmd(self, ctx: commands.Context):
        if self._game_type() != "darksiders":
            await ctx.send("❌ Commande disponible uniquement sur Darksiders.")
            return
        c = self._current_game_data.get("collectibles", {})
        steam = c.get("steam", {})
        artefacts = c.get("artefacts", {})
        life = c.get("life_shards", {})
        wrath = c.get("wrath_shards", {})
        await ctx.send(
            f"📊 Darksiders | "
            f"🏆 Succès : {steam.get('current',0)}/{steam.get('total',0)} | "
            f"🗿 Artefacts : {artefacts.get('current',0)}/{artefacts.get('total',0)} | "
            f"❤️ Vie : {life.get('current',0)}/{life.get('total',0)} | "
            f"💢 Courroux : {wrath.get('current',0)}/{wrath.get('total',0)}"
        )

    @commands.command(name="addsuccess")
    async def addsuccess_cmd(self, ctx: commands.Context):
        await self._increment_collectible(ctx, "steam", "darksiders", "Darksiders")

    @commands.command(name="addartefact")
    async def addartefact_cmd(self, ctx: commands.Context):
        await self._increment_collectible(ctx, "artefacts", "darksiders", "Darksiders")

    @commands.command(name="addlife")
    async def addlife_cmd(self, ctx: commands.Context):
        await self._increment_collectible(ctx, "life_shards", "darksiders", "Darksiders")

    @commands.command(name="addwrath")
    async def addwrath_cmd(self, ctx: commands.Context):
        await self._increment_collectible(ctx, "wrath_shards", "darksiders", "Darksiders")

    # ─── Commandes carrière (lecture seule — tous les viewers) ────────────────

    @commands.command(name="carriere")
    async def carriere_cmd(self, ctx: commands.Context):
        career = get_career()
        await ctx.send(format_carriere(career))

    @commands.command(name="legacy")
    async def legacy_cmd(self, ctx: commands.Context):
        legacy = get_legacy()
        await ctx.send(format_legacy(legacy))

    @commands.command(name="roadmap")
    async def roadmap_cmd(self, ctx: commands.Context):
        roadmap = get_roadmap()
        await ctx.send(format_roadmap(roadmap))

    # ─── Commande finishrun (mod/broadcaster uniquement) ─────────────────────

    @commands.command(name="finishrun")
    async def finishrun_cmd(self, ctx: commands.Context):
        """
        Enregistre le run en cours dans le legacy.
        Usage : !finishrun <type> <sessions> <date_debut>
        Exemple : !finishrun 100% 12 01/07/2026
        """
        if not _is_mod(ctx):
            await ctx.send(f"❌ @{ctx.author.name} Cette commande est réservée aux modérateurs.")
            return

        if not self._current_game_data:
            await ctx.send("❌ Aucun jeu reconnu en cours sur la chaîne.")
            return

        # Parse les arguments : !finishrun <type> <sessions> <date_debut>
        args = ctx.message.content.split()[1:]
        if len(args) < 3:
            await ctx.send(
                "❌ Usage : !finishrun <type> <sessions> <date_debut> "
                "— ex: !finishrun 100% 12 01/07/2026"
            )
            return

        completion = args[0]
        try:
            sessions = int(args[1])
        except ValueError:
            await ctx.send("❌ Le nombre de sessions doit être un entier.")
            return
        started_on = args[2]
        if not is_valid_date(started_on):
            await ctx.send("❌ Date invalide, format attendu : JJ/MM/AAAA (ex: 01/07/2026).")
            return

        game_name = self._current_game_data.get("game", "Jeu inconnu")
        deaths = self.deaths.count

        run = add_run(
            game_name=game_name,
            completion=completion,
            deaths=deaths,
            sessions=sessions,
            started_on=started_on,
        )

        # Met à jour career.json automatiquement
        with career_lock():
            career = get_career()
            career["games_finished"] = career.get("games_finished", 0) + 1
            if completion == "100%":
                career["games_100"] = career.get("games_100", 0) + 1
            career["total_deaths"] = career.get("total_deaths", 0) + deaths
            save_career(career)

        _log_mod_action(ctx, f"!finishrun — {game_name} ({completion}), {deaths} morts, {sessions} sessions")
        await ctx.send(
            f"🏆 Run enregistré ! {game_name} | {completion} | "
            f"💀 {deaths} morts | 🎮 {sessions} sessions | "
            f"Terminé le {run['finished']}"
        )


if __name__ == "__main__":
    asyncio.set_event_loop(asyncio.new_event_loop())
    bot = StreamBot()
    bot.run()

