"""Opt-in /lfg for the Mindo community portrait board. Accept bundled or private ZIPs."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import re
from pathlib import Path
import time
import zipfile

import discord
from discord import app_commands

LOG = logging.getLogger(__name__)
MINDO = 1400787114333044887
GENERAL = 1400848157436280943
ORIGINAL_SQUARES = {f"{x}{y}" for x in "ABCDE" for y in range(1, 8)}
BOARD_44 = ORIGINAL_SQUARES | {f"F{y}" for y in range(1, 8)} | {"A8", "B8"}
SQUARES = BOARD_44 | {"C8"}
COOLDOWN = 3600
MAX_GIF = 5 * 1024 * 1024
BUNDLED_PACK = Path(__file__).resolve().parent / "assets" / "mindo-lfg.zip"


def member_key(member_id: int) -> str:
    """Match the bundled roster without publishing raw member IDs."""
    return hashlib.sha256(f"mindo-lfg:v1:{member_id}".encode("ascii")).hexdigest()


class Portraits:
    """A read-only archive. Only board coordinates are used to read entries."""

    def __init__(self, path: Path):
        self.archive = zipfile.ZipFile(path, "r")
        try:
            names = self.archive.namelist()
            squares = SQUARES if "C8.gif" in names else BOARD_44
            if "F1.gif" not in names:
                # The original 5-column boards had either a portrait or a logo at C4.
                squares = ORIGINAL_SQUARES if "C4.gif" in names else ORIGINAL_SQUARES - {"C4"}
            hashed = "members.sha256.json" in names
            manifest = "members.sha256.json" if hashed else "members.json"
            expected = {manifest} | {s + ".gif" for s in squares}
            if sorted(names) != sorted(expected):
                raise ValueError("Unexpected board contents")
            if self.archive.getinfo(manifest).file_size > 8192:
                raise ValueError("Oversized roster")
            roster = json.loads(self.archive.read(manifest))
            if not isinstance(roster, dict) or len(roster) != len(squares):
                raise ValueError("Invalid roster size")
            pattern = r"[0-9a-f]{64}" if hashed else r"[1-9][0-9]{14,19}"
            if set(roster.values()) != squares or not all(
                re.fullmatch(pattern, key) for key in roster
            ):
                raise ValueError("Invalid board mapping")
            for square in squares:
                name = square + ".gif"
                if not 6 < self.archive.getinfo(name).file_size <= MAX_GIF:
                    raise ValueError("Unexpected GIF size")
                if self.archive.read(name)[:6] not in (b"GIF89a", b"GIF87a"):
                    raise ValueError("Expected a GIF")
            self.squares = roster if hashed else {
                member_key(int(key)): sq for key, sq in roster.items()
            }
        except Exception:
            self.archive.close()
            raise
        self.last_public = {}
        self.busy = set()

    async def show(self, interaction: discord.Interaction):
        async def hint(text):
            await interaction.response.send_message(
                text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
            )

        if interaction.guild_id != MINDO:
            return await hint("This board is only available in Mindo AI.")
        if interaction.channel_id != GENERAL:
            return await hint(f"Use /lfg in <#{GENERAL}> to reveal your GIF.")
        member = interaction.user.id
        square = self.squares.get(member_key(member))
        if square is None:
            return await hint("Your PFP isn't on this board yet 💚")
        if member in self.busy:
            return await hint("Your GIF is already on its way.")
        self.busy.add(member)
        try:
            try:
                data = await asyncio.to_thread(self.archive.read, square + ".gif")
            except (OSError, ValueError, zipfile.BadZipFile, KeyError):
                return await hint("I couldn't load your GIF. Please try again later.")
            last = self.last_public.get(member)
            private = last is not None and time.monotonic() - last < COOLDOWN
            if private:
                text = f"Here's your copy of **{square}** 💚"
            else:
                text = f"**{square}** · <@{member}> · **LFG!** 🚀"
            await interaction.response.defer(ephemeral=private, thinking=True)
            gif = discord.File(io.BytesIO(data), filename=f"Mindo-{square}.gif")
            try:
                await interaction.edit_original_response(
                    content=text, attachments=[gif],
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                # The initial defer created a placeholder. Clear it on a failed upload.
                try:
                    await interaction.delete_original_response()
                except discord.HTTPException:
                    pass
                await interaction.followup.send("Upload failed. Please try /lfg again.", ephemeral=True)
                return
            finally:
                gif.close()
            if not private:
                self.last_public[member] = time.monotonic()
        finally:
            self.busy.discard(member)


def load_board(configured: str) -> Portraits:
    if configured != "bundled":
        try:
            return Portraits(Path(configured))
        except FileNotFoundError:
            LOG.warning("Configured LFG pack is missing. Loading the bundled board.")
    return Portraits(BUNDLED_PACK)


def register_lfg_command(tree: app_commands.CommandTree):
    """The existing command sync picks this up only when a pack is configured."""
    configured = os.getenv("MINDO_LFG_PACK", "").strip()
    if not configured:
        return None
    try:
        board = load_board(configured)
    except Exception as exc:
        LOG.error("LFG disabled. Invalid or inaccessible pack (%s).", type(exc).__name__)
        return None

    LOG.info("Loaded %d LFG portraits.", len(board.squares))

    @tree.command(name="lfg", description="Reveal your animated Mindo PFP in general chat")
    @app_commands.guild_only()
    async def lfg(interaction: discord.Interaction):
        await board.show(interaction)

    return board
