"""Opt-in /lfg for the Mindo community portrait board. Keep the pack out of Git."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
from pathlib import Path
import time
import zipfile

import discord
from discord import app_commands

LOG = logging.getLogger(__name__)
MINDO = 1400787114333044887
GENERAL = 1400848157436280943
SQUARES = {f"{x}{y}" for x in "ABCDE" for y in range(1, 8)}
COOLDOWN = 3600
MAX_GIF = 5 * 1024 * 1024


class Portraits:
    """A read-only archive. Only board coordinates are used to read entries."""

    def __init__(self, path: Path):
        self.archive = zipfile.ZipFile(path, "r")
        try:
            # The first board used its center for the logo.
            squares = SQUARES if "C4.gif" in self.archive.namelist() else SQUARES - {"C4"}
            expected = {"members.json"} | {s + ".gif" for s in squares}
            if sorted(self.archive.namelist()) != sorted(expected):
                raise ValueError("Unexpected board contents")
            if self.archive.getinfo("members.json").file_size > 8192:
                raise ValueError("Oversized roster")
            roster = json.loads(self.archive.read("members.json"))
            if not isinstance(roster, dict) or len(roster) != len(squares):
                raise ValueError("Invalid roster size")
            if set(roster.values()) != squares or not all(
                key.isascii() and key.isdigit() and 15 <= len(key) <= 20
                and str(int(key)) == key for key in roster
            ):
                raise ValueError("Invalid board mapping")
            for square in squares:
                name = square + ".gif"
                if not 6 < self.archive.getinfo(name).file_size <= MAX_GIF:
                    raise ValueError("Unexpected GIF size")
                if self.archive.read(name)[:6] not in (b"GIF89a", b"GIF87a"):
                    raise ValueError("Expected a GIF")
            self.squares = {int(key): sq for key, sq in roster.items()}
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
        square = self.squares.get(member)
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


def register_lfg_command(tree: app_commands.CommandTree):
    """The existing command sync picks this up only when a pack is configured."""
    configured = os.getenv("MINDO_LFG_PACK", "").strip()
    if not configured:
        return None
    try:
        board = Portraits(Path(configured))
    except Exception as exc:
        LOG.error("LFG disabled. Invalid or inaccessible pack (%s).", type(exc).__name__)
        return None

    @tree.command(name="lfg", description="Reveal your animated Mindo PFP in general chat")
    @app_commands.guild_only()
    async def lfg(interaction: discord.Interaction):
        await board.show(interaction)

    return board
