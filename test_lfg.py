import asyncio
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from zipfile import BadZipFile, ZipFile

import discord

import lfg


def fake(member, guild=lfg.MINDO, channel=lfg.GENERAL):
    obj = SimpleNamespace(user=SimpleNamespace(id=member),
                          guild_id=guild, channel_id=channel, posts=[])

    async def direct(text, **kw):
        obj.posts.append((kw["ephemeral"], text, None))

    async def defer(*, ephemeral, thinking):
        assert thinking
        obj.private = ephemeral

    async def edit(*, content, attachments, allowed_mentions):
        assert len(attachments) == 1
        assert allowed_mentions.to_dict()["parse"] == []
        obj.posts.append((obj.private, content, attachments[0].fp.read()))

    obj.response = SimpleNamespace(send_message=direct, defer=defer)
    obj.edit_original_response = edit
    return obj


class LfgTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "set.private.zip"
        self.ids = {100000000000000000 + i: s for i, s in enumerate(sorted(lfg.SQUARES))}
        self.uid = next(iter(self.ids))
        with ZipFile(self.path, "w") as archive:
            archive.writestr("members.json", json.dumps(self.ids))
            for s in self.ids.values():
                archive.writestr(s + ".gif", b"GIF89a" + s.encode())
        self.board = lfg.Portraits(self.path)
        self.addCleanup(self.board.archive.close)

    async def test_each_member_gets_exactly_their_public_gif(self):
        for uid, sq in self.ids.items():
            call = fake(uid)
            await self.board.show(call)
            self.assertEqual(call.posts, [
                (False, f"**{sq}** · <@{uid}> · **LFG!** 🚀", b"GIF89a" + sq.encode())
            ])

    async def test_repeat_is_private_and_expires(self):
        call = fake(self.uid)
        await self.board.show(call)
        await self.board.show(call)
        self.board.last_public[self.uid] -= 3601
        await self.board.show(call)
        self.assertEqual([x[0] for x in call.posts], [False, True, False])
        self.assertEqual(call.posts[0][2], call.posts[1][2])

    async def test_other_locations_and_non_members(self):
        for call in [fake(self.uid, guild=None), fake(self.uid, guild=2),
                     fake(self.uid, channel=9), fake(22)]:
            await self.board.show(call)
            self.assertTrue(call.posts[0][0])
            self.assertIsNone(call.posts[0][2])
        self.assertFalse(self.board.last_public)

    async def test_duplicate_requests_are_serialized(self):
        calls = [fake(self.uid), fake(self.uid)]
        await asyncio.gather(*(self.board.show(c) for c in calls))
        self.assertEqual(sum(not c.posts[0][0] for c in calls), 1)

    async def test_failed_upload_allows_retry(self):
        call = fake(self.uid)

        async def fail(**kw):
            raise OSError("upload")

        call.edit_original_response = fail
        with self.assertRaises(OSError):
            await self.board.show(call)
        retry = fake(self.uid)
        await self.board.show(retry)
        self.assertFalse(retry.posts[0][0])

    async def test_discord_rejects_upload(self):
        call = fake(self.uid)
        call.delete_original_response = AsyncMock()
        call.followup = SimpleNamespace(send=AsyncMock())
        call.edit_original_response = AsyncMock(side_effect=discord.HTTPException(
            SimpleNamespace(status=403, reason="Forbidden"), "fixture"
        ))
        await self.board.show(call)
        call.delete_original_response.assert_awaited_once()
        self.assertTrue(call.followup.send.await_args.kwargs["ephemeral"])
        self.assertNotIn(self.uid, self.board.last_public)
        self.assertNotIn(self.uid, self.board.busy)

    async def test_conditional_registration(self):
        tree = discord.app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))
        with patch.dict(os.environ, {"MINDO_LFG_PACK": ""}):
            self.assertIsNone(lfg.register_lfg_command(tree))
        with patch.dict(os.environ, {"MINDO_LFG_PACK": str(self.path.parent)}):
            with self.assertLogs("lfg", level="ERROR"):
                self.assertIsNone(lfg.register_lfg_command(tree))
        self.assertIsNone(tree.get_command("lfg"))
        with patch.dict(os.environ, {"MINDO_LFG_PACK": str(self.path)}):
            board = lfg.register_lfg_command(tree)
            self.addCleanup(board.archive.close)
            command = tree.get_command("lfg")
            self.assertTrue(command.guild_only)
            self.assertFalse(command.parameters)
            call = fake(self.uid)
            await command.callback(call)
            self.assertFalse(call.posts[0][0])

    def test_bundled_pack_is_complete_without_a_plaintext_roster(self):
        board = lfg.load_board("bundled")
        self.addCleanup(board.archive.close)
        self.assertNotIn("members.json", board.archive.namelist())
        self.assertIn("members.sha256.json", board.archive.namelist())
        self.assertEqual(len(board.squares), 45)
        self.assertEqual(set(board.squares.values()), lfg.SQUARES)

    async def test_missing_mount_uses_bundled_board(self):
        bundled = self.path.with_name("bundled.zip")
        roster = {lfg.member_key(uid): sq for uid, sq in self.ids.items()}
        with ZipFile(bundled, "w") as archive:
            archive.writestr("members.sha256.json", json.dumps(roster))
            for sq in roster.values():
                archive.writestr(sq + ".gif", b"GIF89a" + sq.encode())

        tree = discord.app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))
        with patch.object(lfg, "BUNDLED_PACK", bundled), patch.dict(
            os.environ, {"MINDO_LFG_PACK": str(self.path) + "-absent"}
        ), self.assertLogs("lfg", level="WARNING"):
            board = lfg.register_lfg_command(tree)
        self.addCleanup(board.archive.close)
        call = fake(self.uid)
        await tree.get_command("lfg").callback(call)
        self.assertEqual(call.posts[0][2], b"GIF89a" + self.ids[self.uid].encode())
        self.assertFalse(call.posts[0][0])

    def test_corrupt_override_never_falls_back(self):
        self.board.archive.close()
        self.path.write_bytes(b"bad")
        with self.assertRaises(BadZipFile):
            lfg.load_board(str(self.path))

    def make_pack(self, squares):
        old = self.path.with_name("old.zip")
        members = {uid: sq for uid, sq in self.ids.items() if sq in squares}
        with ZipFile(old, "w") as archive:
            archive.writestr("members.json", json.dumps(members))
            for sq in members.values():
                archive.writestr(sq + ".gif", b"GIF89a" + sq.encode())
        return old, members

    async def test_previous_44_member_board(self):
        old, members = self.make_pack(lfg.BOARD_44)
        board = lfg.Portraits(old)
        self.addCleanup(board.archive.close)
        self.assertEqual(len(board.squares), 44)
        call = fake(next(uid for uid, sq in members.items() if sq == "B8"))
        await board.show(call)
        self.assertEqual(call.posts[0][2], b"GIF89aB8")

    async def test_old_full_board(self):
        old, members = self.make_pack(lfg.ORIGINAL_SQUARES)
        board = lfg.Portraits(old)
        self.addCleanup(board.archive.close)
        self.assertEqual(len(board.squares), 35)
        call = fake(next(uid for uid, sq in members.items() if sq == "C4"))
        await board.show(call)
        self.assertEqual(call.posts[0][2], b"GIF89aC4")

    async def test_old_board_with_center_logo(self):
        old, members = self.make_pack(lfg.ORIGINAL_SQUARES - {"C4"})
        board = lfg.Portraits(old)
        self.addCleanup(board.archive.close)
        self.assertEqual(board.squares, {lfg.member_key(uid): sq for uid, sq in members.items()})
        call = fake(next(uid for uid, sq in self.ids.items() if sq == "C4"))
        await board.show(call)
        self.assertTrue(call.posts[0][0])
        self.assertIsNone(call.posts[0][2])

    def test_incomplete_expansion_refused(self):
        for square in ("C4", "F1", "B8"):
            with self.subTest(square=square):
                bad, _ = self.make_pack(lfg.SQUARES - {square})
                with self.assertRaises(ValueError):
                    lfg.Portraits(bad)

    def test_incomplete_board_refused(self):
        bad = self.path.with_name("bad.zip")
        with ZipFile(bad, "w") as archive:
            archive.writestr("members.json", "{}")
        with self.assertRaises(ValueError):
            lfg.Portraits(bad)

    def test_wired(self):
        source = Path(__file__).with_name("bot.py").read_text(encoding="utf-8")
        self.assertIn("from lfg import register_lfg_command", source)
        self.assertIn("register_lfg_command(tree)", source)
