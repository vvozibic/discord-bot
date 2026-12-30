import discord
import asyncio
import re
import csv
import config
import easyocr
import torch
import io
import os
import json
import time
import tempfile
import urllib.parse
import hashlib
import base64
import hmac
import campaign_link_report
import channel_contributor_report
import message_audit
from member_welcome import MemberWelcomeRelay
from support_panel import SupportPanel, register_support_commands
from region_week import RegionWeek, register_region_week_command
from lfg import register_lfg_command
from command_sync import sync_global_commands
from game_launcher import ForestTrailView, register_game_command
from discord_runtime import build_bot_intents, require_message_content
from faq_announcement import register_faq_command
from faq_editor import register_faq_editor
import database
import x_comment_raffle
from datetime import datetime, timezone, timedelta
from discord.ui.media_gallery import MediaGalleryItem
from profile_card import (
    CARD_ATTACHMENT_NAME,
    build_linked_profile_layout,
    ensure_profile_card,
    get_profile_avatar_path,
    remove_profile_assets,
    save_profile_avatar,
)
from x_profile_image import download_profile_image

# ============================================================
# Config
# ============================================================

# ---- X OAuth2 ----
X_CLIENT_ID = getattr(config, "X_CLIENT_ID", os.getenv("X_CLIENT_ID", "")).strip()
X_CLIENT_SECRET = getattr(config, "X_CLIENT_SECRET", os.getenv("X_CLIENT_SECRET", "")).strip()
X_REDIRECT_URI = getattr(config, "X_REDIRECT_URI", os.getenv("X_REDIRECT_URI", "")).strip()
X_SCOPES = getattr(config, "X_SCOPES", os.getenv("X_SCOPES", "users.read tweet.read")).strip()
X_BEARER_TOKEN = getattr(
    config,
    "X_BEARER_TOKEN",
    os.getenv("X_BEARER_TOKEN", ""),
).strip()
X_RAFFLE_MAX_REPLIES = max(
    1,
    int(
        getattr(
            config,
            "X_RAFFLE_MAX_REPLIES",
            os.getenv("X_RAFFLE_MAX_REPLIES", "5000"),
        )
        or 5000
    ),
)

# ---- Signed link settings ----
LINK_SECRET = getattr(config, "LINK_SECRET", os.getenv("LINK_SECRET", "default-secret-change-me")).strip()
LINK_TTL = 10 * 60  # 10 minutes

# ---- Discord ----
DISCORD_TOKEN = getattr(config, "DISCORD_TOKEN", os.getenv("DISCORD_TOKEN", "")).strip()
DISCORD_GUILD_ID = int(getattr(config, "DISCORD_GUILD_ID", os.getenv("DISCORD_GUILD_ID", "0")) or 0)

# Optional: restrict /verify to one channel (0 = allow everywhere)
VERIFY_CHANNEL_ID = int(getattr(config, "VERIFY_CHANNEL_ID", os.getenv("VERIFY_CHANNEL_ID", "0")) or 0)

# Ascended campaign settings
BELIEVER_CAMPAIGN_CHANNEL_ID = int(
    getattr(
        config,
        "BELIEVER_CAMPAIGN_CHANNEL_ID",
        os.getenv("BELIEVER_CAMPAIGN_CHANNEL_ID", "1400787115008331868"),
    ) or 0
)
BELIEVER_PROOF_CHANNEL_ID = int(
    getattr(
        config,
        "BELIEVER_PROOF_CHANNEL_ID",
        os.getenv("BELIEVER_PROOF_CHANNEL_ID", "1432842655704027259"),
    ) or 0
)
BELIEVER_ROLE_ID = int(
    getattr(
        config,
        "BELIEVER_ROLE_ID",
        os.getenv("BELIEVER_ROLE_ID", "1516725109941993532"),
    ) or 0
)
# 2026-06-19 00:00 Europe/Warsaw == 2026-06-18 22:00 UTC.
BELIEVER_ACTIVITY_AFTER = datetime(2026, 6, 18, 22, 0, tzinfo=timezone.utc)
BELIEVER_CAMPAIGN_BUTTON_CUSTOM_ID = "mindoai:believer-campaign:participate:v1"
BELIEVER_X_LINK_RE = re.compile(r"(?:https?://)?(?:www\.)?x\.com(?:/|\b)", re.IGNORECASE)
BELIEVER_NO_DUPLICATE_EXPORT_HOURS = 108
BELIEVER_NO_DUPLICATE_LINK_EXPORT_HOURS = 150
EXPORT_COMMAND_ROLE_ID = int(
    getattr(
        config,
        "EXPORT_COMMAND_ROLE_ID",
        os.getenv("EXPORT_COMMAND_ROLE_ID", "1400819813122572369"),
    ) or 0
)
AUDIT_CHANNEL_ID = int(
    getattr(
        config,
        "AUDIT_CHANNEL_ID",
        os.getenv("AUDIT_CHANNEL_ID", "1527375658014085292"),
    )
    or 1527375658014085292
)
IMAGE_AUDIT_CHANNEL_ID = int(
    getattr(
        config,
        "IMAGE_AUDIT_CHANNEL_ID",
        os.getenv("IMAGE_AUDIT_CHANNEL_ID", "1400848157436280943"),
    )
    or 1400848157436280943
)
AUDIT_TIMEZONE = (
    getattr(config, "AUDIT_TIMEZONE", os.getenv("AUDIT_TIMEZONE", "Europe/Warsaw"))
    or "Europe/Warsaw"
).strip()
AUDIT_WINNER_COUNT = int(
    getattr(config, "AUDIT_WINNER_COUNT", os.getenv("AUDIT_WINNER_COUNT", "5")) or 5
)
AUDIT_MAX_RANGE_DAYS = max(
    1,
    int(
        getattr(
            config,
            "AUDIT_MAX_RANGE_DAYS",
            os.getenv("AUDIT_MAX_RANGE_DAYS", "31"),
        )
        or 31
    ),
)
AUDIT_MAX_MESSAGES = max(
    1,
    int(
        getattr(
            config,
            "AUDIT_MAX_MESSAGES",
            os.getenv("AUDIT_MAX_MESSAGES", "10000"),
        )
        or 10000
    ),
)
AUDIT_MAX_BUFFER_BYTES = 1024 * 1024 * max(
    1,
    int(
        getattr(
            config,
            "AUDIT_MAX_BUFFER_MB",
            os.getenv("AUDIT_MAX_BUFFER_MB", "8"),
        )
        or 8
    ),
)
MEMBER_EXPORT_FETCH_DELAY_SECONDS = float(
    getattr(
        config,
        "MEMBER_EXPORT_FETCH_DELAY_SECONDS",
        getattr(
            config,
            "BELIEVER_ROLE_EXPORT_MEMBER_FETCH_DELAY_SECONDS",
            os.getenv(
                "MEMBER_EXPORT_FETCH_DELAY_SECONDS",
                os.getenv("BELIEVER_ROLE_EXPORT_MEMBER_FETCH_DELAY_SECONDS", "0.35"),
            ),
        ),
    )
    or 0
)
BELIEVER_BLOCKED_ACCOUNT_CREATION_DATES = {
    (2025, 5, 13),
    (2025, 5, 14),
    (2025, 8, 25),
}
BELIEVER_BLOCKED_ACCOUNT_CREATION_DATES_TEXT = "May 13, 2025, May 14, 2025, or August 25, 2025"
BELIEVER_CAMPAIGN_MESSAGE = """# 72-HOUR CAMPAIGN with $1,000 USDT POOL + UNIQ ROLE

**:moneybag:Rewards:**

• $1,000 USDT - 50 randomly selected participants will receive $20 USDT
• Exclusive Discord Role: <@&1516725109941993532> - every participant will receive it

Despite the temporary suspension of our X account, we continue to build and move forward.

While the timeline for restoring the account remains unclear, it's important for us to stay connected with all of you on one social platform

The main idea of the campaign is simple: be a member of our TG and DS communities and share this with your audience on X


**HOW TO PARTICIPATE:**

1. Make sure you're a follower of our Discord and Telegram communities

Discord: <https://discord.gg/mindoai>
Telegram: <https://t.me/MindoAI>

2. Create a post on X about current campaign (make sure you include links to our ds and tg community)

3. Share link with your X post in this channel: https://discord.com/channels/1400787114333044887/1432842655704027259

4. Click the "Participate in Campaign" button on this announcement

Campaign is LIVE **from now until June 28, 2026, 18:00 UTC.**

After the campaign ends, we will announce the final results and randomly select the winners.<@&1410044936769900696>

LGF MindoAI family :green_heart:"""
BELIEVER_CAMPAIGN_IMAGE_FILE_NAME = "believer-campaign.png"
BELIEVER_CAMPAIGN_IMAGE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "assets",
    BELIEVER_CAMPAIGN_IMAGE_FILE_NAME,
)

# OCR concurrency limiter (important under load)
DEFAULT_OCR_CONCURRENCY = max(1, min(2, os.cpu_count() or 1))
OCR_CONCURRENCY = int(
    getattr(
        config,
        "OCR_CONCURRENCY",
        os.getenv("OCR_CONCURRENCY", str(DEFAULT_OCR_CONCURRENCY))
    ) or DEFAULT_OCR_CONCURRENCY
)
OCR_SEMAPHORE = asyncio.Semaphore(OCR_CONCURRENCY)
OCR_CANVAS_SIZE = int(getattr(config, "OCR_CANVAS_SIZE", os.getenv("OCR_CANVAS_SIZE", "1920")) or 1920)
OCR_BEAM_WIDTH = int(getattr(config, "OCR_BEAM_WIDTH", os.getenv("OCR_BEAM_WIDTH", "5")) or 5)
OCR_BATCH_SIZE = int(getattr(config, "OCR_BATCH_SIZE", os.getenv("OCR_BATCH_SIZE", "1")) or 1)
OCR_WORKERS = int(getattr(config, "OCR_WORKERS", os.getenv("OCR_WORKERS", "0")) or 0)

# Role tier names (fixed, only 3 roles)
BRONZE_CARD_ROLE_NAME = "Bronze card"
SILVER_CARD_ROLE_NAME = "Silver card"
GOLD_CARD_ROLE_NAME = "Gold card"
TIER_ROLE_NAMES = [BRONZE_CARD_ROLE_NAME, SILVER_CARD_ROLE_NAME, GOLD_CARD_ROLE_NAME]
VERIFICATION_DISCORD_LINK = "https://discord.com/channels/1400787114333044887/1489676256541806824/1491513812048678953"

# Tria animation asset rendered from assets/tria-tree-grow-animated.svg.
TRIA_ANIMATION_FILE_NAME = "tria-level.gif"
TRIA_ANIMATION_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "assets",
    "tria-tree-grow.gif",
)
TRIA_ANIMATION_COLOR = 0xFFFFFF

FAQ_IMAGE_FILE_NAME = "mindo-faq-qa.png"
FAQ_IMAGE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "assets",
    FAQ_IMAGE_FILE_NAME,
)
FAQ_COLOR = 0x00FF99
FAQ_ANSWERS = {
    "mindoai_what_is": {
        "label": "What is MindoAI?",
        "answer": (
            "**What is MindoAI?**\n"
            "MindoAI is a platform that helps projects measure and reward real outcomes "
            "across their communities."
        ),
    },
    "mindoai_infofi": {
        "label": "What is performance driven campaign?",
        "answer": (
            "**What is performance driven campaign?**\n"
            "Performance-driven campaign rewards users for meaningful activity, measurable "
            "results, and real contribution."
        ),
    },
    "mindoai_attention": {
        "label": "How is performance in leaderboard measured?",
        "answer": (
            "**How is performance in leaderboard measured?**\n"
            "Through metrics defined here: https://mindoshare.ai/perform\n\n"
            "For each campaign specifically it could be perp volume, engagement, "
            "referrals and their specific actions."
        ),
    },
    "mindoai_rewards": {
        "label": "What types of rewards are available?",
        "answer": (
            "**What types of rewards are available?**\n"
            "There are two main types of rewards:\n\n"
            "1. Token allocations — distributed after the project’s TGE\n"
            "2. USDT rewards — distributed directly in USDT"
        ),
    },
    "mindoai_leaderboard": {
        "label": "How can I move up the leaderboard?",
        "answer": (
            "**How can I move up the leaderboard?**\n"
            "Complete the requirements listed here: https://mindoshare.ai/perform and focus on "
            "delivering stronger results than others on the leaderboard - the better your "
            "performance, the higher your rank can grow."
        ),
    },
    "mindoai_token": {
        "label": "Will MindoAI have a token?",
        "answer": (
            "**Will MindoAI have a token?**\n"
            "Yes - the $MND token. You can already earn an allocation of it by creating, "
            "engaging, and completing activities across the MindoAI ecosystem."
        ),
    },
    "mindoai_community": {
        "label": "How do I contribute to Mindo AI?",
        "answer": (
            "**How do I contribute to Mindo AI?**\n"
            "Become part of our Discord community - join events, be active in the community, "
            "support new members, meet other creators, and unlock roles that highlight your "
            "contributions."
        ),
    },
}

FAQ_ANSWER_ALIASES = {
    "tria_card_what_is": "mindoai_what_is",
    "tria_card_get": "mindoai_infofi",
    "tria_card_tiers": "mindoai_attention",
    "membership_benefits": "mindoai_rewards",
    "membership_roles": "mindoai_leaderboard",
    "membership_update": "mindoai_token",
    "cashback_eligible": "mindoai_community",
    "cashback_claim": "mindoai_community",
    "cashback_timing": "mindoai_rewards",
}

FAQ_CATEGORIES = [
    {
        "placeholder": "MindoAI Basics",
        "custom_id": "mindo_faq_basics_select",
        "values": ["mindoai_what_is", "mindoai_infofi"],
    },
    {
        "placeholder": "Rank Climbing & Rewards",
        "custom_id": "mindo_faq_rewards_select",
        "values": ["mindoai_attention", "mindoai_rewards", "mindoai_leaderboard"],
    },
    {
        "placeholder": "Token Info & Ways to Contribute",
        "custom_id": "mindo_faq_community_select",
        "values": ["mindoai_token", "mindoai_community"],
    },
]

FAQ_LEGACY_CATEGORIES = [
    {
        "placeholder": "Tria Card FAQs",
        "custom_id": "tria_faq_card_select",
        "values": ["tria_card_what_is", "tria_card_get", "tria_card_tiers"],
    },
    {
        "placeholder": "Card Membership FAQs",
        "custom_id": "tria_faq_membership_select",
        "values": ["membership_benefits", "membership_roles", "membership_update"],
    },
    {
        "placeholder": "Cashback FAQs",
        "custom_id": "tria_faq_cashback_select",
        "values": ["cashback_eligible", "cashback_claim", "cashback_timing"],
    },
]

# ============================================================
# OCR Setup
# ============================================================
reader = easyocr.Reader(['en'], gpu=torch.cuda.is_available(), verbose=False)

def run_ocr(image_bytes: bytes):
    return reader.readtext(
        image_bytes,
        decoder="greedy",
        beamWidth=OCR_BEAM_WIDTH,
        batch_size=OCR_BATCH_SIZE,
        workers=OCR_WORKERS,
        paragraph=False,
        detail=1,
        canvas_size=OCR_CANVAS_SIZE,
    )

# ============================================================
# Helper: atomic JSON (kept for compatibility)
# ============================================================
STORE_LOCK = asyncio.Lock()
PENDING_FILE = "oauth_pending.json"
PENDING_TTL_SECONDS = 10 * 60  # 10 minutes

def _load_json_sync(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError:
        return {}

def _atomic_write_json_sync(path: str, data: dict):
    dir_name = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(dir=dir_name, prefix="._tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass

async def _cleanup_pending_locked(pending: dict) -> dict:
    now = int(time.time())
    cleaned = {}
    for state, obj in pending.items():
        created_at = int(obj.get("created_at", 0))
        if now - created_at <= PENDING_TTL_SECONDS:
            cleaned[state] = obj
    return cleaned

async def pending_put(state: str, discord_id: str, code_verifier: str):
    async with STORE_LOCK:
        pending = _load_json_sync(PENDING_FILE)
        pending = await _cleanup_pending_locked(pending)
        pending[state] = {
            "discord_id": discord_id,
            "code_verifier": code_verifier,
            "created_at": int(time.time())
        }
        _atomic_write_json_sync(PENDING_FILE, pending)

async def pending_pop(state: str):
    async with STORE_LOCK:
        pending = _load_json_sync(PENDING_FILE)
        pending = await _cleanup_pending_locked(pending)
        obj = pending.pop(state, None)
        _atomic_write_json_sync(PENDING_FILE, pending)
        return obj


async def _ensure_cached_linked_profile_avatar(discord_id: str, profile_image_url: str | None) -> str | None:
    existing_avatar = get_profile_avatar_path(discord_id)
    if existing_avatar:
        return existing_avatar

    avatar_bytes, content_type = await download_profile_image(profile_image_url)
    return save_profile_avatar(discord_id, avatar_bytes, content_type)

# ============================================================
# Link store helpers (DB)
# ============================================================
async def link_get(discord_id: str):
    return await database.get_link(discord_id)

async def link_delete(discord_id: str):
    return await database.delete_link(discord_id)

# ============================================================
# PKCE helpers (for your FastAPI service)
# ============================================================
def _base64url_no_pad(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("utf-8")

def pkce_challenge_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return _base64url_no_pad(digest)

async def create_signed_start_link(discord_id: str) -> str:
    """
    Generates a signed link to YOUR OAuth server /x/start endpoint.
    Your FastAPI service verifies (discord_id, ts, sig) with LINK_SECRET.
    """
    ts = int(time.time())
    msg = f"{discord_id}:{ts}".encode("utf-8")
    sig = hmac.new(LINK_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    base_url = X_REDIRECT_URI.replace("/x/callback", "")
    params = {"discord_id": discord_id, "ts": ts, "sig": sig}
    return f"{base_url}/x/start?" + urllib.parse.urlencode(params)

# ============================================================
# OCR logic
# ============================================================
def classify_project(results):
    text_blob = " ".join([t[1].lower() for t in results])
    if "wallchain" in text_blob or "quacks" in text_blob or "quack balance" in text_blob:
        return "Wallchain"
    if "kaito" in text_blob or "total yaps" in text_blob or "earned yaps" in text_blob:
        return "Kaito"
    if "xeets earned" in text_blob or ("xeet" in text_blob and "earned" in text_blob):
        return "Xeet"
    if "cookie" in text_blob or "snaps earned" in text_blob or "total snaps" in text_blob:
        return "Cookie"
    if "kol score" in text_blob or "mindoshare" in text_blob:
        return "Mindoshare"
    return "Unknown"

def _extract_numeric_token(text: str, allow_decimal: bool = True):
    clean = text.strip().replace(",", "")
    if not clean:
        return None
    match = re.search(r"\d+(?:\.\d+)?", clean)
    if not match:
        return None
    token = match.group(0)
    if (not allow_decimal) and ("." in token):
        return None
    return token

def extract_mindoshare_score(results):
    kw_bbox = None
    for (bbox, text, prob) in results:
        if "kol score" in text.lower():
            kw_bbox = bbox
            break
    if not kw_bbox:
        return None

    kw_center_x = (kw_bbox[0][0] + kw_bbox[1][0]) / 2
    kw_top_y = kw_bbox[0][1]

    candidates = []
    for (bbox, text, prob) in results:
        if re.match(r'^\d+(\.\d+)?$', text.strip()):
            cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
            cand_bottom_y = bbox[2][1]
            cand_height = bbox[2][1] - bbox[0][1]
            if abs(cand_center_x - kw_center_x) < 100 and cand_bottom_y <= kw_top_y:
                dist = kw_top_y - cand_bottom_y
                candidates.append((cand_height, dist, text))

    candidates.sort(key=lambda x: (-x[0], x[1]))
    return candidates[0][2] if candidates else None

def extract_wallchain_score(results):
    quack_bbox = None
    balance_bbox = None
    quack_balance_bbox = None
    score_bbox = None
    top_bbox = None
    for (bbox, text, prob) in results:
        t = text.lower().strip()
        if "quack balance" in t:
            quack_balance_bbox = bbox
        elif "quack" in t and quack_bbox is None:
            quack_bbox = bbox
        elif "balance" in t and balance_bbox is None:
            balance_bbox = bbox
        if t == "score":
            score_bbox = bbox
        if ("top" in t and "%" in t) or t == "top":
            top_bbox = bbox

    if quack_balance_bbox is None and quack_bbox and balance_bbox:
        quack_center_y = (quack_bbox[0][1] + quack_bbox[2][1]) / 2
        balance_center_y = (balance_bbox[0][1] + balance_bbox[2][1]) / 2
        if abs(quack_center_y - balance_center_y) < 50:
            quack_balance_bbox = [
                [min(quack_bbox[0][0], balance_bbox[0][0]), min(quack_bbox[0][1], balance_bbox[0][1])],
                [max(quack_bbox[1][0], balance_bbox[1][0]), min(quack_bbox[1][1], balance_bbox[1][1])],
                [max(quack_bbox[2][0], balance_bbox[2][0]), max(quack_bbox[2][1], balance_bbox[2][1])],
                [min(quack_bbox[3][0], balance_bbox[3][0]), max(quack_bbox[3][1], balance_bbox[3][1])],
            ]

    if quack_balance_bbox:
        label_left_x = min(p[0] for p in quack_balance_bbox)
        label_right_x = max(p[0] for p in quack_balance_bbox)
        label_center_x = (label_left_x + label_right_x) / 2
        label_bottom_y = max(quack_balance_bbox[2][1], quack_balance_bbox[3][1])
        balance_candidates = []
        for (bbox, text, prob) in results:
            if "%" in text:
                continue
            clean_text = _extract_numeric_token(text, allow_decimal=True)
            if not clean_text:
                continue
            try:
                value = float(clean_text)
            except ValueError:
                continue
            if value <= 0:
                continue

            cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
            cand_top_y = min(bbox[0][1], bbox[1][1])
            cand_height = max(bbox[2][1], bbox[3][1]) - min(bbox[0][1], bbox[1][1])

            if (
                label_left_x - 80 <= cand_center_x <= label_right_x + 420
                and label_bottom_y - 15 <= cand_top_y <= label_bottom_y + 260
            ):
                vertical_dist = abs(cand_top_y - (label_bottom_y + 35))
                horizontal_dist = abs(cand_center_x - (label_center_x - 20))
                decimal_bonus = 1 if "." in clean_text else 0
                balance_candidates.append((decimal_bonus, cand_height, -(vertical_dist + horizontal_dist), clean_text))

        balance_candidates.sort(key=lambda x: (-x[0], -x[1], -x[2]))
        if balance_candidates:
            return balance_candidates[0][3]

    if top_bbox:
        top_center_x = (top_bbox[0][0] + top_bbox[1][0]) / 2
        top_top_y = min(top_bbox[0][1], top_bbox[1][1])
        top_candidates = []
        for (bbox, text, prob) in results:
            clean_text = _extract_numeric_token(text, allow_decimal=False)
            if not clean_text:
                continue
            try:
                value = int(clean_text)
            except ValueError:
                continue
            if value <= 0:
                continue
            cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
            cand_bottom_y = max(bbox[2][1], bbox[3][1])
            cand_height = max(bbox[2][1], bbox[3][1]) - min(bbox[0][1], bbox[1][1])
            if abs(cand_center_x - top_center_x) < 180 and cand_bottom_y <= top_top_y:
                dist = top_top_y - cand_bottom_y
                if dist <= 180:
                    top_candidates.append((cand_height, dist, clean_text))

        top_candidates.sort(key=lambda x: (-x[0], x[1]))
        if top_candidates:
            return top_candidates[0][2]

    if not score_bbox:
        return None

    score_left_x = min(p[0] for p in score_bbox)
    score_right_x = max(p[0] for p in score_bbox)
    score_bottom_y = max(score_bbox[2][1], score_bbox[3][1])
    search_left_x = score_left_x - 40
    search_right_x = score_right_x + 340
    search_top_y = score_bottom_y + 10

    candidates = []
    for (bbox, text, prob) in results:
        clean_text = _extract_numeric_token(text, allow_decimal=False)
        if not clean_text:
            continue
        try:
            value = int(clean_text)
        except ValueError:
            continue
        if value <= 0:
            continue

        cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
        cand_top_y = min(bbox[0][1], bbox[1][1])
        cand_height = max(bbox[2][1], bbox[3][1]) - min(bbox[0][1], bbox[1][1])

        if search_left_x <= cand_center_x <= search_right_x and cand_top_y >= search_top_y:
            dist = cand_top_y - search_top_y
            if dist <= 300:
                digit_bonus = 1 if len(clean_text) >= 2 else 0
                candidates.append((digit_bonus, cand_height, dist, clean_text))

    candidates.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return candidates[0][3] if candidates else None

def extract_kaito_score(results):
    total_bbox = None
    yaps_bbox = None
    for (bbox, text, prob) in results:
        t = text.lower().strip()
        if "total" in t and "yaps" in t:
            total_bbox = bbox
            yaps_bbox = bbox
            break
        if t == "total":
            total_bbox = bbox
        if t == "yaps":
            yaps_bbox = bbox

    label_bbox = None
    if total_bbox and yaps_bbox:
        dist_x = abs((total_bbox[0][0] + total_bbox[1][0]) / 2 - (yaps_bbox[0][0] + yaps_bbox[1][0]) / 2)
        dist_y = abs(total_bbox[2][1] - yaps_bbox[0][1])
        label_bbox = yaps_bbox if (dist_x < 150 and dist_y < 50) else yaps_bbox
    elif yaps_bbox:
        label_bbox = yaps_bbox
    elif total_bbox:
        label_bbox = total_bbox

    if not label_bbox:
        return None

    label_center_x = (label_bbox[0][0] + label_bbox[1][0]) / 2
    label_bottom_y = label_bbox[2][1]

    candidates = []
    for (bbox, text, prob) in results:
        clean_text = text.strip().replace(',', '')
        if re.match(r'^\d+(\.\d+)?$', clean_text):
            cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
            cand_top_y = bbox[0][1]
            cand_height = bbox[2][1] - bbox[0][1]
            if abs(cand_center_x - label_center_x) < 300 and cand_top_y >= label_bottom_y:
                dist = cand_top_y - label_bottom_y
                candidates.append((cand_height, dist, clean_text))

    candidates.sort(key=lambda x: (-x[0], x[1]))
    return candidates[0][2] if candidates else None

def extract_xeet_score(results):
    label_bbox = None

    for (bbox, text, prob) in results:
        t = text.lower().strip()
        if "xeets earned" in t or ("xeet" in t and "earned" in t):
            label_bbox = bbox
            break

    if not label_bbox:
        xeet_bbox = None
        earned_bbox = None
        for (bbox, text, prob) in results:
            t = text.lower().strip()
            if xeet_bbox is None and "xeet" in t:
                xeet_bbox = bbox
            if earned_bbox is None and "earned" in t:
                earned_bbox = bbox
        if xeet_bbox and earned_bbox:
            xeet_center_y = (xeet_bbox[0][1] + xeet_bbox[2][1]) / 2
            earned_center_y = (earned_bbox[0][1] + earned_bbox[2][1]) / 2
            if abs(xeet_center_y - earned_center_y) < 60:
                label_bbox = [
                    [min(xeet_bbox[0][0], earned_bbox[0][0]), min(xeet_bbox[0][1], earned_bbox[0][1])],
                    [max(xeet_bbox[1][0], earned_bbox[1][0]), min(xeet_bbox[1][1], earned_bbox[1][1])],
                    [max(xeet_bbox[2][0], earned_bbox[2][0]), max(xeet_bbox[2][1], earned_bbox[2][1])],
                    [min(xeet_bbox[3][0], earned_bbox[3][0]), max(xeet_bbox[3][1], earned_bbox[3][1])],
                ]

    if not label_bbox:
        return None

    label_center_x = (label_bbox[0][0] + label_bbox[1][0]) / 2
    label_top_y = label_bbox[0][1]

    candidates = []
    for (bbox, text, prob) in results:
        clean_text = text.strip().replace(',', '')
        if re.match(r'^\d+(\.\d+)?$', clean_text):
            cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
            cand_bottom_y = bbox[2][1]
            cand_height = bbox[2][1] - bbox[0][1]
            if abs(cand_center_x - label_center_x) < 200 and cand_bottom_y <= label_top_y:
                dist = label_top_y - cand_bottom_y
                candidates.append((cand_height, dist, clean_text))

    candidates.sort(key=lambda x: (-x[0], x[1]))
    return candidates[0][2] if candidates else None

def extract_cookie_score(results):
    label_bbox = None
    total_bbox = None
    snaps_bbox = None
    earned_bbox = None

    for (bbox, text, prob) in results:
        t = text.lower().strip()
        if "total snaps earned" in t:
            label_bbox = bbox
            break
        if total_bbox is None and t == "total":
            total_bbox = bbox
        if snaps_bbox is None and "snaps" in t:
            snaps_bbox = bbox
        if earned_bbox is None and "earned" in t:
            earned_bbox = bbox

    if label_bbox is None and total_bbox and snaps_bbox and earned_bbox:
        y_total = (total_bbox[0][1] + total_bbox[2][1]) / 2
        y_snaps = (snaps_bbox[0][1] + snaps_bbox[2][1]) / 2
        y_earned = (earned_bbox[0][1] + earned_bbox[2][1]) / 2
        if max(abs(y_total - y_snaps), abs(y_snaps - y_earned), abs(y_total - y_earned)) < 70:
            label_bbox = [
                [min(total_bbox[0][0], snaps_bbox[0][0], earned_bbox[0][0]), min(total_bbox[0][1], snaps_bbox[0][1], earned_bbox[0][1])],
                [max(total_bbox[1][0], snaps_bbox[1][0], earned_bbox[1][0]), min(total_bbox[1][1], snaps_bbox[1][1], earned_bbox[1][1])],
                [max(total_bbox[2][0], snaps_bbox[2][0], earned_bbox[2][0]), max(total_bbox[2][1], snaps_bbox[2][1], earned_bbox[2][1])],
                [min(total_bbox[3][0], snaps_bbox[3][0], earned_bbox[3][0]), max(total_bbox[3][1], snaps_bbox[3][1], earned_bbox[3][1])],
            ]

    if not label_bbox:
        return None

    label_left_x = min(p[0] for p in label_bbox)
    label_right_x = max(p[0] for p in label_bbox)
    label_center_x = (label_left_x + label_right_x) / 2
    label_bottom_y = max(label_bbox[2][1], label_bbox[3][1])

    candidates = []
    for (bbox, text, prob) in results:
        if "%" in text:
            continue
        clean_text = _extract_numeric_token(text, allow_decimal=True)
        if not clean_text:
            continue
        try:
            value = float(clean_text)
        except ValueError:
            continue
        if value <= 0:
            continue

        cand_center_x = (bbox[0][0] + bbox[1][0]) / 2
        cand_top_y = min(bbox[0][1], bbox[1][1])
        cand_height = max(bbox[2][1], bbox[3][1]) - min(bbox[0][1], bbox[1][1])

        if (
            label_left_x - 120 <= cand_center_x <= label_right_x + 260
            and label_bottom_y - 20 <= cand_top_y <= label_bottom_y + 260
        ):
            vertical_dist = abs(cand_top_y - (label_bottom_y + 35))
            horizontal_dist = abs(cand_center_x - label_center_x)
            candidates.append((vertical_dist + 0.6 * horizontal_dist, -cand_height, clean_text))

    candidates.sort(key=lambda x: (x[0], x[1]))
    return candidates[0][2] if candidates else None

HANDLE_PATTERN = re.compile(r'@([A-Za-z0-9_]{1,15})')
HANDLE_BODY_PATTERN = re.compile(r'^[A-Za-z0-9_]{1,15}$')


def _normalize_handle(value: str | None) -> str | None:
    if not value:
        return None

    clean = value.strip().strip("`'\".,;:!?)]}>").lstrip("@").strip("`'\".,;:!?)]}>").lower()
    if HANDLE_BODY_PATTERN.fullmatch(clean or ""):
        return clean
    return None


def extract_handles(results) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()
    tokens = []

    def add_candidate(candidate: str | None) -> None:
        normalized = _normalize_handle(candidate)
        if normalized and normalized not in seen:
            seen.add(normalized)
            candidates.append(normalized)

    for (bbox, text, prob) in results:
        token_text = (text or "").strip()
        if not token_text:
            continue

        for match in HANDLE_PATTERN.findall(token_text):
            add_candidate(match)

        xs = [point[0] for point in bbox]
        ys = [point[1] for point in bbox]
        tokens.append(
            {
                "text": token_text,
                "left": min(xs),
                "right": max(xs),
                "top": min(ys),
                "bottom": max(ys),
                "height": max(1, max(ys) - min(ys)),
                "center_y": (min(ys) + max(ys)) / 2,
            }
        )

    tokens.sort(key=lambda token: (token["top"], token["left"]))

    for index, token in enumerate(tokens):
        if token["text"].replace(" ", "") != "@":
            continue

        max_gap = max(40, round(token["height"] * 2.5))
        for next_token in tokens[index + 1 : index + 4]:
            if next_token["left"] < token["right"]:
                continue

            same_line_tolerance = max(token["height"], next_token["height"], 18)
            if abs(next_token["center_y"] - token["center_y"]) > same_line_tolerance:
                if next_token["center_y"] > token["center_y"]:
                    break
                continue

            gap = next_token["left"] - token["right"]
            if gap > max_gap:
                break

            add_candidate(next_token["text"])
            break

    return candidates

# ============================================================
# Result + Role mapping
# ============================================================
class VerificationResult:
    def __init__(self, detected_score, project="Unknown", handle_match_error=None):
        self.detected_score = detected_score
        self.project = project
        self.handle_match_error = handle_match_error
        self.role_name = None

        if detected_score and not handle_match_error:
            try:
                val = float(str(detected_score).replace(',', '').strip())

                if project == "Kaito":
                    if 50 < val < 200:
                        self.role_name = BRONZE_CARD_ROLE_NAME
                    elif 200 <= val < 1000:
                        self.role_name = SILVER_CARD_ROLE_NAME
                    elif val >= 1000:
                        self.role_name = GOLD_CARD_ROLE_NAME

                elif project == "Wallchain":
                    if 10 < val <= 75:
                        self.role_name = BRONZE_CARD_ROLE_NAME
                    elif 76 <= val <= 400:
                        self.role_name = SILVER_CARD_ROLE_NAME
                    elif val >= 401:
                        self.role_name = GOLD_CARD_ROLE_NAME

                elif project == "Cookie":
                    if 10 <= val <= 200:
                        self.role_name = BRONZE_CARD_ROLE_NAME
                    elif 201 <= val <= 400:
                        self.role_name = SILVER_CARD_ROLE_NAME
                    elif val >= 401:
                        self.role_name = GOLD_CARD_ROLE_NAME

                elif project == "Xeet":
                    if 100 <= val <= 300:
                        self.role_name = BRONZE_CARD_ROLE_NAME
                    elif 301 <= val < 1100:
                        self.role_name = SILVER_CARD_ROLE_NAME
                    elif val >= 1100:
                        self.role_name = GOLD_CARD_ROLE_NAME

                else:
                    self.role_name = None
            except ValueError:
                self.role_name = None


def resolve_profile_card_tier(result: VerificationResult) -> str | None:
    if result.handle_match_error or not result.detected_score:
        return None

    if result.role_name == BRONZE_CARD_ROLE_NAME:
        return "bronze"
    if result.role_name == SILVER_CARD_ROLE_NAME:
        return "silver"
    if result.role_name == GOLD_CARD_ROLE_NAME:
        return "gold"
    return "bronze"

# ============================================================
# Discord bot (Slash commands + V2 replies)
# ============================================================
intents = build_bot_intents()

client = discord.Client(intents=intents)
tree = discord.app_commands.CommandTree(client)
register_faq_command(tree)
register_faq_editor(tree)
register_game_command(tree)
support_panel = SupportPanel.from_env()
register_support_commands(tree, support_panel)
region_week = RegionWeek.from_env()
register_region_week_command(tree, region_week)
register_lfg_command(tree)
member_welcome_relay = MemberWelcomeRelay(
    source_channel_id=config.WELCOME_SOURCE_CHANNEL_ID,
    target_channel_id=config.WELCOME_TARGET_CHANNEL_ID,
)

SYNCED_COMMANDS = {}
PERSISTENT_VIEWS_REGISTERED = False

def slash_cmd_mention(name: str) -> str:
    cmd = SYNCED_COMMANDS.get(name)
    if not cmd:
        return f"`/{name}`"

    mention = getattr(cmd, "mention", None)
    if mention:
        return mention

    cmd_id = getattr(cmd, "id", None)
    if cmd_id:
        return f"</{name}:{cmd_id}>"

    return f"`/{name}`"

def _require_verify_channel(interaction: discord.Interaction) -> bool:
    return (VERIFY_CHANNEL_ID == 0) or (interaction.channel_id == VERIFY_CHANNEL_ID)

def _result_color(result: VerificationResult) -> int:
    if result.handle_match_error:
        return 0xED4245
    if result.detected_score:
        return 0x57F287
    return 0xED4245

def _display_name(user) -> str:
    return getattr(user, "display_name", None) or getattr(user, "name", "Member")

async def get_believer_channel(guild: discord.Guild, channel_id: int):
    get_channel_or_thread = getattr(guild, "get_channel_or_thread", None)
    channel = (
        get_channel_or_thread(channel_id)
        if callable(get_channel_or_thread)
        else guild.get_channel(channel_id)
    )

    if channel is None:
        try:
            channel = await client.fetch_channel(channel_id)
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            return None

    if getattr(getattr(channel, "guild", None), "id", guild.id) != guild.id:
        return None

    return channel

async def get_believer_campaign_channel(guild: discord.Guild):
    return await get_believer_channel(guild, BELIEVER_CAMPAIGN_CHANNEL_ID)

async def get_believer_proof_channel(guild: discord.Guild):
    return await get_believer_channel(guild, BELIEVER_PROOF_CHANNEL_ID)

def member_has_role(member: discord.Member, role_id: int) -> bool:
    return any(role.id == role_id for role in member.roles)

async def require_export_command_role(interaction: discord.Interaction) -> bool:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True,
        )
        return False

    if not EXPORT_COMMAND_ROLE_ID:
        await interaction.response.send_message(
            "Export command role ID is not configured.",
            ephemeral=True,
        )
        return False

    if not member_has_role(interaction.user, EXPORT_COMMAND_ROLE_ID):
        await interaction.response.send_message(
            f"You need the <@&{EXPORT_COMMAND_ROLE_ID}> role to use export commands.",
            ephemeral=True,
        )
        return False

    return True

async def build_believer_user_ids_csv(channel, after: datetime) -> tuple[bytes, int, int]:
    users: dict[int, dict[str, object]] = {}
    scanned_messages = 0

    async for message in channel.history(
        limit=None,
        after=after,
        oldest_first=True,
    ):
        scanned_messages += 1
        if getattr(message.author, "bot", False):
            continue

        user_id = int(message.author.id)
        user = users.setdefault(
            user_id,
            {
                "message_count": 0,
                "first_message_at": message.created_at,
                "last_message_at": message.created_at,
            },
        )
        user["message_count"] = int(user["message_count"]) + 1
        user["last_message_at"] = message.created_at

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["user_id", "message_count", "first_message_at_utc", "last_message_at_utc"])
    for user_id in sorted(users):
        user = users[user_id]
        first_message_at = user["first_message_at"]
        last_message_at = user["last_message_at"]
        writer.writerow(
            [
                user_id,
                user["message_count"],
                first_message_at.isoformat() if isinstance(first_message_at, datetime) else "",
                last_message_at.isoformat() if isinstance(last_message_at, datetime) else "",
            ]
        )

    return output.getvalue().encode("utf-8-sig"), len(users), scanned_messages

async def build_believer_no_duplicate_user_ids_csv(
    channel,
    after: datetime,
) -> tuple[bytes, dict[str, int]]:
    messages: list[tuple[int, str]] = []
    scanned_messages = 0

    async for message in channel.history(
        limit=None,
        after=after,
        oldest_first=True,
    ):
        scanned_messages += 1
        if getattr(message.author, "bot", False):
            continue

        messages.append((int(message.author.id), message.content or ""))

    user_ids, stats = campaign_link_report.find_no_duplicate_x_proof_user_ids(messages)
    stats["scanned_messages"] = scanned_messages
    csv_bytes = campaign_link_report.build_user_id_csv(user_ids)
    return csv_bytes, stats

async def build_believer_no_duplicate_user_links_csv(
    channel,
    after: datetime,
) -> tuple[bytes, dict[str, int]]:
    messages: list[tuple[int, str]] = []
    scanned_messages = 0

    async for message in channel.history(
        limit=None,
        after=after,
        oldest_first=True,
    ):
        scanned_messages += 1
        if getattr(message.author, "bot", False):
            continue

        messages.append((int(message.author.id), message.content or ""))

    rows, stats = campaign_link_report.find_no_duplicate_x_proof_user_link_rows(messages)
    stats["scanned_messages"] = scanned_messages
    csv_bytes = campaign_link_report.build_user_link_csv(rows)
    return csv_bytes, stats

async def fetch_guild_member_for_export(
    guild: discord.Guild,
    user_id: int,
    *,
    max_attempts: int = 3,
) -> tuple[discord.Member | None, str]:
    cached_member = guild.get_member(user_id)
    if cached_member is not None:
        return cached_member, "cache"

    if MEMBER_EXPORT_FETCH_DELAY_SECONDS > 0:
        await asyncio.sleep(MEMBER_EXPORT_FETCH_DELAY_SECONDS)

    for attempt in range(max_attempts):
        try:
            return await guild.fetch_member(user_id), "ok"
        except discord.NotFound:
            return None, "not_found"
        except discord.HTTPException as exc:
            status = getattr(exc, "status", None)
            if status in {500, 502, 503, 504} and attempt < max_attempts - 1:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            return None, f"http_{status or 'unknown'}"

    return None, "http_unknown"

def apply_member_role_export_status(
    user: dict[str, object],
    member: discord.Member,
    role_id: int,
    fetch_status: str,
) -> None:
    user["nickname"] = member.display_name
    user["currently_in_guild"] = True
    user["has_role"] = any(role.id == role_id for role in member.roles)
    user["member_fetch_status"] = fetch_status

async def build_believer_role_check_csv(
    guild: discord.Guild,
    channel,
    role_id: int,
    after: datetime,
) -> tuple[bytes, dict[str, int]]:
    users: dict[int, dict[str, object]] = {}
    scanned_messages = 0

    async for message in channel.history(
        limit=None,
        after=after,
        oldest_first=True,
    ):
        scanned_messages += 1
        if getattr(message.author, "bot", False):
            continue

        user_id = int(message.author.id)
        author = message.author
        user = users.setdefault(
            user_id,
            {
                "user_id": user_id,
                "nickname": getattr(message.author, "display_name", str(message.author)),
                "message_count": 0,
                "currently_in_guild": "unknown",
                "has_role": "unknown",
                "member_fetch_status": "pending",
                "first_message_at": message.created_at,
                "last_message_at": message.created_at,
            },
        )
        user["message_count"] = int(user["message_count"]) + 1
        user["last_message_at"] = message.created_at
        if isinstance(author, discord.Member):
            apply_member_role_export_status(user, author, role_id, "message_member")

    for user_id, user in users.items():
        if user["member_fetch_status"] != "pending":
            continue

        member, fetch_status = await fetch_guild_member_for_export(guild, user_id)
        user["member_fetch_status"] = fetch_status

        if fetch_status == "not_found":
            user["currently_in_guild"] = False
            user["has_role"] = False
            continue
        if member is None:
            user["currently_in_guild"] = "unknown"
            user["has_role"] = "unknown"
            continue

        apply_member_role_export_status(user, member, role_id, fetch_status)

    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "user_id",
            "nickname",
            "message_count",
            "currently_in_guild",
            "has_role",
            "member_fetch_status",
            "first_message_at_utc",
            "last_message_at_utc",
        ],
        lineterminator="\n",
    )
    writer.writeheader()
    for user_id in sorted(users):
        user = users[user_id]
        first_message_at = user["first_message_at"]
        last_message_at = user["last_message_at"]
        writer.writerow(
            {
                "user_id": user["user_id"],
                "nickname": user["nickname"],
                "message_count": user["message_count"],
                "currently_in_guild": user["currently_in_guild"],
                "has_role": user["has_role"],
                "member_fetch_status": user["member_fetch_status"],
                "first_message_at_utc": first_message_at.isoformat() if isinstance(first_message_at, datetime) else "",
                "last_message_at_utc": last_message_at.isoformat() if isinstance(last_message_at, datetime) else "",
            }
        )

    total_users = len(users)
    with_role = sum(1 for user in users.values() if user["has_role"] is True)
    left_guild = sum(1 for user in users.values() if user["member_fetch_status"] == "not_found")
    without_role = sum(
        1
        for user in users.values()
        if user["currently_in_guild"] is True and user["has_role"] is False
    )
    lookup_failed = sum(
        1
        for user in users.values()
        if str(user["member_fetch_status"]).startswith("http_")
    )
    stats = {
        "scanned_messages": scanned_messages,
        "total_users": total_users,
        "with_role": with_role,
        "without_role": without_role,
        "left_guild": left_guild,
        "lookup_failed": lookup_failed,
    }

    return output.getvalue().encode("utf-8-sig"), stats

async def build_channel_contributors_csv(
    guild: discord.Guild,
    channel,
    after: datetime | None,
) -> tuple[bytes, dict[str, int]]:
    users: dict[int, dict[str, object]] = {}
    scanned_messages = 0
    channel_id = int(getattr(channel, "id"))
    channel_name = getattr(channel, "name", str(channel_id))
    history_kwargs: dict[str, object] = {
        "limit": None,
        "oldest_first": True,
    }
    if after is not None:
        history_kwargs["after"] = after

    async for message in channel.history(**history_kwargs):
        scanned_messages += 1
        recorded = channel_contributor_report.update_contributor_from_message(
            users,
            message,
            channel_id=channel_id,
            channel_name=channel_name,
        )
        if not recorded:
            continue

        author = message.author
        if isinstance(author, discord.Member):
            channel_contributor_report.apply_member_identity(
                users[int(author.id)],
                author,
                "message_member",
            )

    for user_id, user in users.items():
        if user["member_fetch_status"] != "pending":
            continue

        member, fetch_status = await fetch_guild_member_for_export(guild, user_id)
        user["member_fetch_status"] = fetch_status
        if fetch_status == "not_found":
            user["currently_in_guild"] = False
            continue
        if member is None:
            user["currently_in_guild"] = "unknown"
            continue

        channel_contributor_report.apply_member_identity(user, member, fetch_status)

    rows = list(users.values())
    stats = channel_contributor_report.build_channel_contributor_stats(
        rows,
        scanned_messages,
    )
    return channel_contributor_report.build_channel_contributor_csv(rows), stats

def _audit_iso_utc(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def _audit_message_row(
    message: discord.Message,
    audit_window: message_audit.AuditWindow,
) -> dict[str, object]:
    """Convert a Discord message into the canonical JSON-safe audit row."""
    author = message.author
    created_at = message.created_at.astimezone(timezone.utc)
    edited_at = message.edited_at.astimezone(timezone.utc) if message.edited_at else None
    attachments = []
    for attachment in message.attachments:
        attachments.append(
            {
                "id": str(attachment.id),
                "filename": attachment.filename,
                "content_type": attachment.content_type,
                "size": attachment.size,
                "url": attachment.url,
                "proxy_url": attachment.proxy_url,
                "description": getattr(attachment, "description", None),
                "spoiler": attachment.is_spoiler(),
            }
        )

    return {
        "message_id": str(message.id),
        "timestamp_local": created_at.astimezone(audit_window.zone).isoformat(),
        "timestamp_utc": _audit_iso_utc(created_at),
        "author_id": str(author.id),
        # Discord does not retain a historical nickname on the message object;
        # this is the member's display name when the report is generated.
        "nickname": getattr(author, "display_name", getattr(author, "name", "")),
        "username": getattr(author, "name", ""),
        "global_name": getattr(author, "global_name", None) or "",
        "content": message.content or "",
        "attachments": attachments,
        "sticker_count": len(message.stickers),
        "embed_count": len(message.embeds),
        "edited_timestamp_local": (
            edited_at.astimezone(audit_window.zone).isoformat() if edited_at else ""
        ),
        "edited_timestamp_utc": _audit_iso_utc(edited_at),
        "message_type": getattr(message.type, "name", str(message.type)),
        "jump_url": message.jump_url,
    }

def message_has_x_link(message: discord.Message) -> bool:
    return bool(BELIEVER_X_LINK_RE.search(message.content or ""))

def extract_believer_x_proofs(message: discord.Message) -> list[tuple[str, str]]:
    return campaign_link_report.extract_x_status_proofs(message.content or "")

async def find_duplicate_believer_x_proof(
    channel,
    message: discord.Message,
) -> tuple[str, str, discord.Message] | None:
    proofs = extract_believer_x_proofs(message)
    if not proofs:
        return None

    current_author_id = getattr(message.author, "id", None)
    current_timestamp = message.edited_at or message.created_at
    proof_status_ids = {status_id for _, status_id in proofs}
    proof_handles_by_status_id = {status_id: handle for handle, status_id in proofs}

    async for existing_message in channel.history(
        limit=None,
        after=BELIEVER_ACTIVITY_AFTER,
        oldest_first=False,
    ):
        if existing_message.id == message.id:
            continue
        if getattr(existing_message.author, "id", None) == current_author_id:
            continue
        if existing_message.created_at >= current_timestamp:
            continue

        for _, existing_status_id in extract_believer_x_proofs(existing_message):
            if existing_status_id in proof_status_ids:
                return (
                    proof_handles_by_status_id.get(existing_status_id, ""),
                    existing_status_id,
                    existing_message,
                )

    return None

def member_has_blocked_believer_creation_date(member: discord.Member) -> bool:
    created_at = getattr(member, "created_at", None)
    if created_at is None:
        return False
    return (created_at.year, created_at.month, created_at.day) in BELIEVER_BLOCKED_ACCOUNT_CREATION_DATES

async def delete_believer_proof_message(
    message: discord.Message | None,
    *,
    reason: str = "Ineligible Ascended campaign proof",
) -> bool:
    if message is None:
        return False

    try:
        await message.delete(reason=reason)
    except (discord.Forbidden, discord.NotFound, discord.HTTPException):
        return False

    return True

async def maybe_delete_duplicate_believer_x_proof(message: discord.Message) -> bool:
    if not BELIEVER_PROOF_CHANNEL_ID:
        return False
    if getattr(message.author, "bot", False):
        return False
    if getattr(message.channel, "id", None) != BELIEVER_PROOF_CHANNEL_ID:
        return False
    if not extract_believer_x_proofs(message):
        return False

    try:
        duplicate = await find_duplicate_believer_x_proof(message.channel, message)
    except (discord.Forbidden, discord.HTTPException):
        return False

    if duplicate is None:
        return False

    return await delete_believer_proof_message(
        message,
        reason="Duplicate Ascended campaign X proof link",
    )

async def find_member_believer_x_link(
    channel,
    user_id: int,
) -> tuple[bool, bool, discord.Message | None, tuple[discord.Message, str, str, discord.Message] | None]:
    saw_member_message = False
    duplicate_proof = None

    async for message in channel.history(
        limit=None,
        after=BELIEVER_ACTIVITY_AFTER,
        oldest_first=False,
    ):
        if getattr(message.author, "id", None) != user_id:
            continue

        saw_member_message = True
        if message_has_x_link(message):
            duplicate = await find_duplicate_believer_x_proof(channel, message)
            if duplicate is not None:
                handle, status_id, original_message = duplicate
                if duplicate_proof is None:
                    duplicate_proof = (message, handle, status_id, original_message)
                continue
            return True, saw_member_message, message, None

    return False, saw_member_message, None, duplicate_proof

async def assign_believer_role(member: discord.Member) -> tuple[bool, str]:
    if not BELIEVER_ROLE_ID:
        return False, "Ascended role ID is not configured."

    role = member.guild.get_role(BELIEVER_ROLE_ID)
    if role is None:
        return False, f"Could not find the Ascended role `<@&{BELIEVER_ROLE_ID}>` in this server."

    if member_has_blocked_believer_creation_date(member):
        return False, (
            "Discord accounts created on "
            f"{BELIEVER_BLOCKED_ACCOUNT_CREATION_DATES_TEXT} are not eligible for this campaign."
        )

    if role in member.roles:
        return True, f"You already have {role.mention}."

    try:
        await member.add_roles(role, reason="Ascended campaign participation")
    except discord.Forbidden:
        return False, (
            "I don't have permission to assign this role. "
            "Please grant **Manage Roles** and place my bot role above the Ascended role."
        )
    except discord.HTTPException as exc:
        return False, f"Discord rejected the role update: {exc}"

    return True, f"{role.mention} assigned."

def build_tria_level_embed(member_name: str, level: int) -> discord.Embed:
    embed = discord.Embed(
        color=TRIA_ANIMATION_COLOR,
        title=f"{member_name} reached Level {level}",
        description="Tria tree form unlocked.",
    )
    embed.set_image(url=f"attachment://{TRIA_ANIMATION_FILE_NAME}")
    embed.set_footer(text="Tria")
    return embed

def build_faq_embeds(include_image: bool = False) -> list[discord.Embed]:
    main_embed = discord.Embed(
        color=FAQ_COLOR,
        title="MindoAI Q&A",
        description="Choose a topic below, then select the question you’re interested in to view its answer privately.",
    )
    if include_image:
        main_embed.set_image(url=f"attachment://{FAQ_IMAGE_FILE_NAME}")

    return [main_embed]

class FAQSelect(discord.ui.Select):
    def __init__(
        self,
        placeholder: str,
        custom_id: str,
        values: list[str],
        row: int,
    ):
        options = [
            discord.SelectOption(
                label=FAQ_ANSWERS[FAQ_ANSWER_ALIASES.get(value, value)]["label"],
                value=value,
            )
            for value in values
        ]
        super().__init__(
            placeholder=placeholder,
            custom_id=custom_id,
            min_values=1,
            max_values=1,
            options=options,
            row=row,
        )

    async def callback(self, interaction: discord.Interaction):
        selected_value = self.values[0]
        answer_key = FAQ_ANSWER_ALIASES.get(selected_value, selected_value)
        answer = FAQ_ANSWERS.get(answer_key, {}).get(
            "answer",
            "This FAQ answer is not configured yet.",
        )
        await interaction.response.send_message(answer, ephemeral=True)

class FAQView(discord.ui.View):
    def __init__(self, categories: list[dict] | None = None):
        super().__init__(timeout=None)
        for row, category in enumerate(categories or FAQ_CATEGORIES):
            self.add_item(
                FAQSelect(
                    placeholder=category["placeholder"],
                    custom_id=category["custom_id"],
                    values=category["values"],
                    row=row,
                )
            )

class LegacyFAQView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        for row, category in enumerate(FAQ_LEGACY_CATEGORIES):
            self.add_item(
                FAQSelect(
                    placeholder=category["placeholder"],
                    custom_id=category["custom_id"],
                    values=category["values"],
                    row=row,
                )
            )

class BelieverCampaignView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Participate in Campaign",
        style=discord.ButtonStyle.success,
        emoji="<:004:1420713409346928650>",
        custom_id=BELIEVER_CAMPAIGN_BUTTON_CUSTOM_ID,
    )
    async def participate(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "This button can only be used inside the server.",
                ephemeral=True,
            )
            return

        if not await require_message_content(interaction, client.intents):
            return

        if not BELIEVER_PROOF_CHANNEL_ID:
            await interaction.response.send_message(
                "Proof channel ID is not configured.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        channel = await get_believer_proof_channel(interaction.guild)
        if channel is None or not hasattr(channel, "history"):
            await interaction.followup.send(
                f"I can't access <#{BELIEVER_PROOF_CHANNEL_ID}> to check your message.",
                ephemeral=True,
            )
            return

        try:
            has_x_link, saw_member_message, proof_message, duplicate_proof = await find_member_believer_x_link(
                channel,
                interaction.user.id,
            )
        except discord.Forbidden:
            await interaction.followup.send(
                f"I need **Read Message History** permission in <#{BELIEVER_PROOF_CHANNEL_ID}>.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as exc:
            await interaction.followup.send(
                f"Discord rejected the message history check: {exc}",
                ephemeral=True,
            )
            return

        if duplicate_proof is not None:
            duplicate_message, handle, status_id, original_message = duplicate_proof
            proof_deleted = await delete_believer_proof_message(
                duplicate_message,
                reason="Duplicate Ascended campaign X proof link",
            )
            delete_message = (
                "Your duplicate proof message has been deleted."
                if proof_deleted
                else "I couldn't delete your duplicate proof message. Please check my **Manage Messages** permission."
            )
            await interaction.followup.send(
                "That X post link was already used by another participant, "
                f"so it is not eligible for this campaign. Detected `x.com/{handle}/status/{status_id}`. "
                f"{delete_message} Share your own X post link, then press **Participate in Campaign** again.",
                ephemeral=True,
            )
            return

        if not has_x_link:
            if saw_member_message:
                not_found_message = (
                    "I found a message from you in "
                    f"<#{BELIEVER_PROOF_CHANNEL_ID}>, but it doesn't contain an `x.com` link. "
                    "Share your X post link as plain text, then press **Participate** again."
                )
            else:
                not_found_message = (
                    "I couldn't find a message from you in "
                    f"<#{BELIEVER_PROOF_CHANNEL_ID}> after **June 19, 2026**. "
                    "Share your X post link there first, then press **Participate** again."
                )

            await interaction.followup.send(
                not_found_message,
                ephemeral=True,
            )
            return

        if member_has_blocked_believer_creation_date(interaction.user):
            proof_deleted = await delete_believer_proof_message(proof_message)
            delete_message = (
                "Your proof message has been deleted."
                if proof_deleted
                else "I couldn't delete your proof message. Please check my **Manage Messages** permission."
            )
            await interaction.followup.send(
                "Discord accounts created on "
                f"{BELIEVER_BLOCKED_ACCOUNT_CREATION_DATES_TEXT} are not eligible for this campaign. "
                f"{delete_message}",
                ephemeral=True,
            )
            return

        ok, message = await assign_believer_role(interaction.user)
        if ok:
            await interaction.followup.send(
                f"You're in. {message}",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"Your message was found, but I couldn't assign the role. {message}",
                ephemeral=True,
            )

class XLinkLayout(discord.ui.LayoutView):
    def __init__(self, link: str, verify_mention: str):
        super().__init__(timeout=LINK_TTL)

        container = discord.ui.Container(accent_color=0x1DA1F2)

        container.add_item(
            discord.ui.TextDisplay("**🔗 Link Your X Account**")
        )

        container.add_item(
            discord.ui.TextDisplay(
                "To use verification, you must link your X account."
            )
        )

        row = discord.ui.ActionRow()
        row.add_item(
            discord.ui.Button(
                label="Connect X Account",
                style=discord.ButtonStyle.link,
                url=link,
                emoji="🔵",
            )
        )
        container.add_item(row)

        container.add_item(
            discord.ui.TextDisplay(
                "After you see ✅ **Success** in your browser, come back here "
                f"and click {verify_mention} to auto-open the verification command."
            )
        )

        container.add_item(
            discord.ui.TextDisplay("⏱️ Link expires in 10 minutes")
        )

        self.add_item(container)

class GetMyCardCampaignLayout(discord.ui.LayoutView):
    def __init__(self, link: str, verify_mention: str):
        super().__init__(timeout=LINK_TTL)

        container = discord.ui.Container(accent_color=0x1DA1F2)

        container.add_item(
            discord.ui.TextDisplay(
                "# <:004:1420713409346928650>  Gmindo, to obtain all benefits from our new campaign follow this steps!"
            )
        )

        container.add_item(
            discord.ui.TextDisplay(
                "**1.** Click on **Connect X Account** button"
            )
        )

        row = discord.ui.ActionRow()
        row.add_item(
            discord.ui.Button(
                label="Connect X Account",
                style=discord.ButtonStyle.link,
                url=link,
                emoji="🔵",
            )
        )
        container.add_item(row)

        container.add_item(
            discord.ui.TextDisplay(
                f"**2.** After that click {verify_mention} and attach image with your previous score "
                f"from **Kaito, Wallchain, Cookie, Xeet** ({VERIFICATION_DISCORD_LINK})"
            )
        )

        container.add_item(
            discord.ui.TextDisplay(
                "**3.** Obtain one of 3 roles based on your previous KOL achievements\n\n"
                f"<@&1489932156938489957> - for smaller impact on X space\n"
                f"<@&1489932159295688855> - for mid impact\n"
                f"<@&1489932161002766447> - for the top impact"
            )
        )

        self.add_item(container)

class VerificationResultLayout(discord.ui.LayoutView):
    def __init__(
        self,
        member: discord.Member,
        x_link: dict | None,
        result: VerificationResult,
        role_note: str | None = None,
        profile_card_url: str | None = None,
    ):
        super().__init__(timeout=LINK_TTL)

        container = discord.ui.Container(accent_color=_result_color(result))
        verify_mention = slash_cmd_mention("verify")

        if result.handle_match_error:
            status_text = (
                f"❌ **Identity Check Failed**\n"
                f"{result.handle_match_error}\n"
                f"Verification requires a visible @handle that matches your linked X account."
            )
        elif result.detected_score:
            status_text = f"✅ **Verification Successful**\nFound **{result.project}** score!\n\n"
        else:
            status_text = (
                f"❌ **Verification Failed**\n"
                f"Could not detect a **{result.project}** score.\n"
                f"Please ensure the image is clear and uncropped."
            )

        container.add_item(
            discord.ui.TextDisplay(f"**{member.display_name}**")
        )

        if profile_card_url:
            container.add_item(
                discord.ui.MediaGallery(
                    MediaGalleryItem(
                        profile_card_url,
                        description="Linked X profile card",
                    )
                )
            )

        container.add_item(
            discord.ui.TextDisplay(status_text)
        )

        x_handle = None
        details = []
        if result.detected_score:
            details.append(f"**🎯 Score**\n`{result.detected_score}`")
        if result.role_name:
            details.append(f"**🎭 Role**\n`{result.role_name}`")

        if x_link:
            x_user = x_link.get("x_username")
            x_handle = f"[@{x_user}](https://x.com/{x_user})"
            is_verified = bool(x_link.get("verified")) or (
                str(x_link.get("verified_type") or "").lower() in {"blue", "business", "government"}
            )
            if is_verified:
                x_handle += " ☑️"
            if result.detected_score and not result.handle_match_error:
                details.append(f"**🔗 X Account**\n{x_handle}")
        else:
            details.append("**🔗 X Account**\n*Not Linked*")

        if x_handle and (result.handle_match_error or not result.detected_score):
            container.add_item(
                discord.ui.Separator(
                    visible=False,
                    spacing=discord.SeparatorSpacing.small,
                )
            )
            container.add_item(
                discord.ui.TextDisplay(VERIFICATION_DISCORD_LINK)
            )
            container.add_item(
                discord.ui.TextDisplay(x_handle)
            )
        if details:
            container.add_item(
                discord.ui.Separator(
                    visible=False,
                    spacing=discord.SeparatorSpacing.large,
                )
            )
            container.add_item(
                discord.ui.TextDisplay("\n\n".join(details))
            )

        if role_note:
            container.add_item(
                discord.ui.TextDisplay(f"**⚠️ Role assignment**\n{role_note}")
            )

        if result.handle_match_error or not result.detected_score:
            retry_copy = (
                f"Click {verify_mention} again and upload a clearer uncropped screenshot."
            )
            if result.handle_match_error:
                retry_copy = (
                    f"Click {verify_mention} again and upload a screenshot that clearly shows your linked X handle."
                )

            container.add_item(
                discord.ui.TextDisplay(f"**Retry**\n{retry_copy}")
            )

            retry_row = discord.ui.ActionRow()
            retry_button = discord.ui.Button(
                label="Retry /verify",
                style=discord.ButtonStyle.primary,
                emoji="🔁",
            )

            async def retry_callback(interaction: discord.Interaction) -> None:
                await interaction.response.send_message(
                    retry_copy,
                    ephemeral=True,
                )

            retry_button.callback = retry_callback
            retry_row.add_item(retry_button)
            container.add_item(retry_row)

        container.add_item(
            discord.ui.TextDisplay("Mindo AI Verifier")
        )

        self.add_item(container)

def build_link_layout(link: str) -> discord.ui.LayoutView:
    verify_mention = slash_cmd_mention("verify")
    return XLinkLayout(link, verify_mention)

def build_getmycard_layout(link: str) -> discord.ui.LayoutView:
    verify_mention = slash_cmd_mention("verify")
    return GetMyCardCampaignLayout(link, verify_mention)

def build_result_layout(
    member: discord.Member,
    x_link: dict | None,
    result: VerificationResult,
    role_note: str | None = None,
    profile_card_url: str | None = None,
) -> discord.ui.LayoutView:
    return VerificationResultLayout(member, x_link, result, role_note, profile_card_url)

async def ensure_tier_roles(guild: discord.Guild) -> dict:
    roles = {}
    for name in TIER_ROLE_NAMES:
        role = discord.utils.get(guild.roles, name=name)
        if role is None:
            try:
                role = await guild.create_role(name=name, reason="Create verifier tier role")
            except discord.Forbidden:
                role = None
        roles[name] = role
    return roles

async def assign_tier_role(member: discord.Member, role_name: str) -> tuple[bool, str]:
    if role_name not in TIER_ROLE_NAMES:
        return False, "Invalid tier role name."

    guild = member.guild
    roles_map = await ensure_tier_roles(guild)
    target_role = roles_map.get(role_name)

    if target_role is None:
        return False, (
            "I don't have permission to create/manage roles. "
            "Please grant **Manage Roles** and place my bot role above the tier roles."
        )

    to_remove = []
    for n in TIER_ROLE_NAMES:
        if n == role_name:
            continue
        r = roles_map.get(n) or discord.utils.get(guild.roles, name=n)
        if r and r in member.roles:
            to_remove.append(r)

    try:
        if to_remove:
            await member.remove_roles(*to_remove, reason="Update verifier tier role")
        if target_role not in member.roles:
            await member.add_roles(target_role, reason="Verifier tier role assignment")
    except discord.Forbidden:
        return False, (
            "I don't have permission to modify your roles. "
            "Check role hierarchy (my role must be above tier roles)."
        )

    return True, "Role assigned."

# -----------------------------
# Slash commands
# -----------------------------
@tree.command(name="xlink", description="Link your X account for verification")
async def xlink_cmd(interaction: discord.Interaction):
    if not interaction.user:
        return

    await database.upsert_user_identity(str(interaction.user.id), str(interaction.user))
    link = await create_signed_start_link(str(interaction.user.id))
    layout = build_link_layout(link)

    await interaction.response.send_message(
        view=layout,
        ephemeral=True,
    )

@tree.command(name="getmycard", description="Show campaign onboarding steps")
async def getmycard_cmd(interaction: discord.Interaction):
    if not interaction.user:
        return

    await database.upsert_user_identity(str(interaction.user.id), str(interaction.user))
    link = await create_signed_start_link(str(interaction.user.id))
    layout = build_getmycard_layout(link)

    await interaction.response.send_message(
        view=layout,
        ephemeral=True,
    )

@tree.command(name="faq", description="Post the MindoAI Q&A panel")
@discord.app_commands.default_permissions(manage_messages=True)
@discord.app_commands.guild_only()
async def faq_cmd(interaction: discord.Interaction):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True,
        )
        return

    if not interaction.user.guild_permissions.manage_messages:
        await interaction.response.send_message(
            "You need Manage Messages permission to post the FAQ panel.",
            ephemeral=True,
        )
        return

    include_image = os.path.exists(FAQ_IMAGE_PATH)
    send_kwargs = {
        "embeds": build_faq_embeds(include_image=include_image),
        "view": FAQView(),
    }
    if include_image:
        send_kwargs["file"] = discord.File(FAQ_IMAGE_PATH, filename=FAQ_IMAGE_FILE_NAME)

    await interaction.response.send_message(**send_kwargs)

@tree.command(name="postbelievercampaign", description="Post the Ascended campaign announcement")
@discord.app_commands.default_permissions(manage_messages=True)
@discord.app_commands.guild_only()
async def postbelievercampaign_cmd(interaction: discord.Interaction):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message(
            "This command can only be used in a server.",
            ephemeral=True,
        )
        return

    if not interaction.user.guild_permissions.manage_messages:
        await interaction.response.send_message(
            "You need Manage Messages permission to post the campaign announcement.",
            ephemeral=True,
        )
        return

    if not BELIEVER_CAMPAIGN_CHANNEL_ID:
        await interaction.response.send_message(
            "Ascended campaign channel ID is not configured.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    channel = await get_believer_campaign_channel(interaction.guild)
    if channel is None or not hasattr(channel, "send"):
        await interaction.followup.send(
            f"I can't access <#{BELIEVER_CAMPAIGN_CHANNEL_ID}> to post the announcement.",
            ephemeral=True,
        )
        return

    try:
        send_kwargs = {
            "content": BELIEVER_CAMPAIGN_MESSAGE,
            "view": BelieverCampaignView(),
            "suppress_embeds": True,
        }
        if os.path.exists(BELIEVER_CAMPAIGN_IMAGE_PATH):
            send_kwargs["file"] = discord.File(
                BELIEVER_CAMPAIGN_IMAGE_PATH,
                filename=BELIEVER_CAMPAIGN_IMAGE_FILE_NAME,
            )

        message = await channel.send(**send_kwargs)
    except discord.Forbidden:
        await interaction.followup.send(
            "I need permission to send messages in the campaign channel.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the announcement message: {exc}",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        f"Ascended campaign announcement posted: {message.jump_url}",
        ephemeral=True,
    )

@tree.command(name="exportcampaignuserids", description="Export campaign proof user IDs from the last 24 hours")
@discord.app_commands.guild_only()
async def exportcampaignuserids_cmd(interaction: discord.Interaction):
    if not await require_export_command_role(interaction):
        return

    if not BELIEVER_PROOF_CHANNEL_ID:
        await interaction.response.send_message(
            "Proof channel ID is not configured.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    channel = await get_believer_proof_channel(interaction.guild)
    if channel is None or not hasattr(channel, "history"):
        await interaction.followup.send(
            f"I can't access <#{BELIEVER_PROOF_CHANNEL_ID}> to export campaign user IDs.",
            ephemeral=True,
        )
        return

    exported_at = datetime.now(timezone.utc)
    after = exported_at - timedelta(hours=24)

    try:
        csv_bytes, unique_user_count, scanned_message_count = await build_believer_user_ids_csv(
            channel,
            after,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            f"I need **Read Message History** permission in <#{BELIEVER_PROOF_CHANNEL_ID}>.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the message history export: {exc}",
            ephemeral=True,
        )
        return

    file = discord.File(
        io.BytesIO(csv_bytes),
        filename=f"campaign_user_ids_last_24h_{exported_at.strftime('%Y%m%d_%H%M%S')}.csv",
    )
    await interaction.followup.send(
        (
            f"Exported {unique_user_count} unique user IDs from "
            f"{scanned_message_count} messages in <#{BELIEVER_PROOF_CHANNEL_ID}> "
            "over the last 24 hours."
        ),
        file=file,
        ephemeral=True,
    )

@tree.command(name="108-hours-no-duplicates", description="Export 108h campaign users without reused X proofs")
@discord.app_commands.guild_only()
async def export_108_hours_no_duplicates_cmd(interaction: discord.Interaction):
    if not await require_export_command_role(interaction):
        return

    if not await require_message_content(interaction, client.intents):
        return

    if not BELIEVER_PROOF_CHANNEL_ID:
        await interaction.response.send_message(
            "Proof channel ID is not configured.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    channel = await get_believer_proof_channel(interaction.guild)
    if channel is None or not hasattr(channel, "history"):
        await interaction.followup.send(
            f"I can't access <#{BELIEVER_PROOF_CHANNEL_ID}> to export campaign user IDs.",
            ephemeral=True,
        )
        return

    exported_at = datetime.now(timezone.utc)
    after = exported_at - timedelta(hours=BELIEVER_NO_DUPLICATE_EXPORT_HOURS)

    try:
        csv_bytes, stats = await build_believer_no_duplicate_user_ids_csv(
            channel,
            after,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            f"I need **Read Message History** permission in <#{BELIEVER_PROOF_CHANNEL_ID}>.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the no-duplicate campaign export: {exc}",
            ephemeral=True,
        )
        return

    file = discord.File(
        io.BytesIO(csv_bytes),
        filename=f"campaign_no_duplicate_user_ids_last_108h_{exported_at.strftime('%Y%m%d_%H%M%S')}.csv",
    )
    await interaction.followup.send(
        (
            f"Scanned {stats['scanned_messages']} messages in <#{BELIEVER_PROOF_CHANNEL_ID}> "
            f"over the last {BELIEVER_NO_DUPLICATE_EXPORT_HOURS} hours.\n"
            f"Users with X proof links: {stats['proof_user_count']}\n"
            f"Excluded for reused X status links: {stats['disqualified_user_count']}\n"
            f"Unique X status links: {stats['unique_status_count']}\n"
            f"Exported eligible Discord IDs: {stats['eligible_user_count']}"
        ),
        file=file,
        ephemeral=True,
    )

@tree.command(name="150h-no-duplicates-links", description="Export 150h eligible users with all links")
@discord.app_commands.guild_only()
async def export_150_hours_no_duplicates_links_cmd(interaction: discord.Interaction):
    if not await require_export_command_role(interaction):
        return

    if not await require_message_content(interaction, client.intents):
        return

    if not BELIEVER_PROOF_CHANNEL_ID:
        await interaction.response.send_message(
            "Proof channel ID is not configured.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    channel = await get_believer_proof_channel(interaction.guild)
    if channel is None or not hasattr(channel, "history"):
        await interaction.followup.send(
            f"I can't access <#{BELIEVER_PROOF_CHANNEL_ID}> to export campaign user links.",
            ephemeral=True,
        )
        return

    exported_at = datetime.now(timezone.utc)
    after = exported_at - timedelta(hours=BELIEVER_NO_DUPLICATE_LINK_EXPORT_HOURS)

    try:
        csv_bytes, stats = await build_believer_no_duplicate_user_links_csv(
            channel,
            after,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            f"I need **Read Message History** permission in <#{BELIEVER_PROOF_CHANNEL_ID}>.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the no-duplicate campaign link export: {exc}",
            ephemeral=True,
        )
        return

    file = discord.File(
        io.BytesIO(csv_bytes),
        filename=f"campaign_no_duplicate_user_links_last_150h_{exported_at.strftime('%Y%m%d_%H%M%S')}.csv",
    )
    await interaction.followup.send(
        (
            f"Scanned {stats['scanned_messages']} messages in <#{BELIEVER_PROOF_CHANNEL_ID}> "
            f"over the last {BELIEVER_NO_DUPLICATE_LINK_EXPORT_HOURS} hours.\n"
            f"Users with X proof links: {stats['proof_user_count']}\n"
            f"Excluded for reused X status links: {stats['disqualified_user_count']}\n"
            f"Unique X status links: {stats['unique_status_count']}\n"
            f"Exported eligible Discord IDs with all links: {stats['eligible_user_count']}"
        ),
        file=file,
        ephemeral=True,
    )

@tree.command(name="exportcampaignrolecheck", description="Export last 128 hours campaign nicknames with Ascended role status")
@discord.app_commands.guild_only()
async def exportcampaignrolecheck_cmd(interaction: discord.Interaction):
    if not await require_export_command_role(interaction):
        return

    if not BELIEVER_PROOF_CHANNEL_ID:
        await interaction.response.send_message(
            "Proof channel ID is not configured.",
            ephemeral=True,
        )
        return

    if not BELIEVER_ROLE_ID:
        await interaction.response.send_message(
            "Ascended role ID is not configured.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    channel = await get_believer_proof_channel(interaction.guild)
    if channel is None or not hasattr(channel, "history"):
        await interaction.followup.send(
            f"I can't access <#{BELIEVER_PROOF_CHANNEL_ID}> to export campaign role status.",
            ephemeral=True,
        )
        return

    exported_at = datetime.now(timezone.utc)
    after = exported_at - timedelta(hours=128)

    try:
        csv_bytes, stats = await build_believer_role_check_csv(
            interaction.guild,
            channel,
            BELIEVER_ROLE_ID,
            after,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "I need permission to read message history and fetch members for this export.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the campaign role export: {exc}",
            ephemeral=True,
        )
        return

    file = discord.File(
        io.BytesIO(csv_bytes),
        filename=f"campaign_role_check_last_128h_{exported_at.strftime('%Y%m%d_%H%M%S')}.csv",
    )
    await interaction.followup.send(
        (
            f"Users who messaged in <#{BELIEVER_PROOF_CHANNEL_ID}> during the last 128 hours: "
            f"{stats['total_users']}\n"
            f"Have <@&{BELIEVER_ROLE_ID}>: {stats['with_role']}\n"
            f"In guild without role: {stats['without_role']}\n"
            f"No longer in guild: {stats['left_guild']}\n"
            f"Member lookups failed: {stats['lookup_failed']}\n"
            f"Messages scanned: {stats['scanned_messages']}"
        ),
        file=file,
        ephemeral=True,
    )

async def _run_message_audit_command(
    interaction: discord.Interaction,
    *,
    start: str,
    end: str,
    timezone_name: str,
    winner_count: int,
    channel: discord.TextChannel | None,
    default_channel_id: int,
    image_only: bool,
):
    """Run a bounded audit with optional image-attachment filtering."""
    if not await require_export_command_role(interaction):
        return

    if not await require_message_content(interaction, client.intents):
        return

    if not 1 <= winner_count <= 25:
        await interaction.response.send_message(
            "`winner_count` must be between 1 and 25.",
            ephemeral=True,
        )
        return

    try:
        audit_window = message_audit.parse_audit_window(start, end, timezone_name)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    local_duration = (
        audit_window.end_exclusive_local.replace(tzinfo=None)
        - audit_window.start_local.replace(tzinfo=None)
    )
    if local_duration > timedelta(days=AUDIT_MAX_RANGE_DAYS):
        await interaction.response.send_message(
            (
                f"The requested range is longer than the configured "
                f"{AUDIT_MAX_RANGE_DAYS}-day safety limit. Run shorter ranges or "
                "raise `AUDIT_MAX_RANGE_DAYS`."
            ),
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)
    channel_id = channel.id if channel else default_channel_id

    try:
        audit_channel = channel or await get_believer_channel(
            interaction.guild,
            channel_id,
        )
        if audit_channel is None or not hasattr(audit_channel, "history"):
            await interaction.followup.send(
                f"I cannot access a readable text channel at <#{channel_id}>.",
                ephemeral=True,
            )
            return

        if getattr(getattr(audit_channel, "guild", None), "id", None) != interaction.guild.id:
            await interaction.followup.send(
                "The audit channel does not belong to this server.",
                ephemeral=True,
            )
            return

        scan_result = await message_audit.scan_channel_messages(
            audit_channel,
            audit_window,
            _audit_message_row,
            max_messages=AUDIT_MAX_MESSAGES,
            max_buffer_bytes=AUDIT_MAX_BUFFER_BYTES,
            message_filter=(
                message_audit.message_has_image_attachment if image_only else None
            ),
        )

        if scan_result.safety_limit_reason:
            await interaction.followup.send(
                (
                    f"The audit stopped safely because the range contains "
                    f"{scan_result.safety_limit_reason}. No partial raffle was "
                    "performed. "
                    "Run a shorter range or raise the corresponding `AUDIT_MAX_*` "
                    "environment setting."
                ),
                ephemeral=True,
            )
            return

        rows = scan_result.rows
        winners = message_audit.select_winners(rows, winner_count)
        metadata = {
            **audit_window.metadata(),
            "generated_at_utc": _audit_iso_utc(datetime.now(timezone.utc)),
            "guild_id": str(interaction.guild.id),
            "guild_name": interaction.guild.name,
            "channel_id": str(audit_channel.id),
            "channel_name": audit_channel.name,
            "requested_winner_count": winner_count,
            "fetched_message_count": scan_result.fetched_messages,
            "excluded_bot_message_count": scan_result.excluded_bot_messages,
            "excluded_filtered_message_count": (
                scan_result.excluded_filtered_messages
            ),
            "safety_limits": {
                "maximum_range_days": AUDIT_MAX_RANGE_DAYS,
                "maximum_scanned_messages": AUDIT_MAX_MESSAGES,
                "maximum_buffer_bytes": AUDIT_MAX_BUFFER_BYTES,
            },
            "message_filter": (
                "At least one Discord image attachment is required. Image MIME "
                "types are preferred, with recognized image filename extensions "
                "as a fallback."
                if image_only
                else "All non-bot user messages in the requested range."
            ),
            "raffle_rule": (
                "One entry per unique non-bot Discord author ID among messages "
                "with image attachments."
                if image_only
                else "One entry per unique non-bot Discord author ID."
            ),
            "attachment_policy": (
                "Only messages with at least one image attachment are retained. "
                "Text and additional attachments on qualifying messages are "
                "preserved. Image contents are not OCRed."
                if image_only
                else (
                    "Attachment-only, sticker-only, embed-only, and empty-text "
                    "user messages are retained. Image contents are not OCRed."
                )
            ),
            "nickname_note": (
                "Nickname is the display name visible when the report was generated, "
                "not a guaranteed historical nickname."
            ),
        }
        csv_bytes = message_audit.build_message_csv(rows)
        json_bytes = message_audit.build_json_export(metadata, rows, winners)

        upload_limit = interaction.guild.filesize_limit
        oversized = [
            ("CSV", len(csv_bytes)),
            ("JSON", len(json_bytes)),
        ]
        oversized = [(name, size) for name, size in oversized if size > upload_limit]
        if oversized:
            details = ", ".join(
                f"{name} {size / (1024 * 1024):.1f} MB" for name, size in oversized
            )
            await interaction.followup.send(
                (
                    f"The audit completed, but the export exceeds this server's "
                    f"{upload_limit / (1024 * 1024):.1f} MB upload limit ({details}). "
                    "Run a shorter date range."
                ),
                ephemeral=True,
            )
            return

        filename_start = audit_window.start_utc.strftime("%Y%m%dT%H%MZ")
        filename_end = audit_window.end_exclusive_utc.strftime("%Y%m%dT%H%MZ")
        filename_prefix = "image-sender-audit" if image_only else "message-audit"
        filename_stem = (
            f"{filename_prefix}-{audit_channel.id}-{filename_start}-{filename_end}"
        )
        files = [
            discord.File(io.BytesIO(csv_bytes), filename=f"{filename_stem}.csv"),
            discord.File(io.BytesIO(json_bytes), filename=f"{filename_stem}.json"),
        ]

        if winners:
            winner_lines = []
            visible_winners = winners[:10]
            for index, winner in enumerate(visible_winners, start=1):
                display_name = discord.utils.escape_markdown(
                    winner["nickname"] or winner["username"] or winner["author_id"]
                )
                sample_limit = 160 if len(visible_winners) <= 5 else 80
                sample = discord.utils.escape_markdown(
                    winner["content_piece"][:sample_limit]
                )
                winner_lines.append(
                    f"{index}. **{display_name}** (`{winner['author_id']}`) — {sample}"
                )
            if len(winners) > len(visible_winners):
                winner_lines.append(
                    f"…and {len(winners) - len(visible_winners)} more listed in JSON."
                )
            winner_summary = "\n".join(winner_lines)
        else:
            winner_summary = (
                "No eligible non-bot image senders were found."
                if image_only
                else "No eligible non-bot users were found."
            )

        message_label = "image-bearing messages" if image_only else "messages"
        user_label = "unique image senders" if image_only else "unique users"
        winner_label = "Random image-sender winners" if image_only else "Random winners"

        await interaction.followup.send(
            (
                f"Exported {len(rows)} {message_label} from "
                f"{len(message_audit.unique_users(rows))} {user_label} in "
                f"<#{audit_channel.id}>.\n\n"
                f"**{winner_label}**\n{winner_summary}"
            ),
            files=files,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.Forbidden:
        await interaction.followup.send(
            (
                f"I cannot read <#{channel_id}>. Grant the bot **View Channel** "
                "and **Read Message History** permissions."
            ),
            ephemeral=True,
        )
    except discord.NotFound:
        await interaction.followup.send(
            f"I could not find channel `{channel_id}`.",
            ephemeral=True,
        )
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord could not complete the audit: {exc}",
            ephemeral=True,
        )


def _x_draw_text(value: str, limit: int) -> str:
    text = " ".join((value or "").split()) or "[No visible text]"
    text = discord.utils.escape_mentions(discord.utils.escape_markdown(text))
    if len(text) <= limit:
        return text
    return f"{text[: max(0, limit - 1)].rstrip()}…"


def build_x_comment_draw_embed(
    draw: x_comment_raffle.XCommentDraw,
    *,
    reused: bool = False,
    is_redraw: bool = False,
    redraw_reason: str | None = None,
    option_mismatch: bool = False,
) -> discord.Embed:
    post_url = f"https://x.com/i/web/status/{draw.post_id}"
    selection_rule = (
        "one entry per unique X author"
        if draw.unique_authors
        else "one entry per eligible direct comment"
    )
    status = "Authorized redraw" if is_redraw else "Initial draw"
    if reused:
        status = (
            "Saved redraw returned — no reroll or X API read occurred"
            if is_redraw
            else "Saved draw returned — no reroll or X API read occurred"
        )

    description = (
        f"**Post:** [`{draw.post_id}`]({post_url})\n"
        f"**Eligible direct comments:** {draw.eligible_comment_count:,}\n"
        f"**Unique eligible authors:** {draw.unique_author_count:,}\n"
        f"**Selection rule:** {selection_rule}\n"
        f"**Status:** {status}"
    )
    if option_mismatch:
        description += (
            "\n\nThe requested options differ from the saved draw, so the saved "
            "winner count and selection rule were retained."
        )
    if redraw_reason:
        description += f"\n**Redraw reason:** {_x_draw_text(redraw_reason, 300)}"

    try:
        embed_timestamp = datetime.fromisoformat(
            draw.drawn_at_utc.replace("Z", "+00:00")
        )
    except ValueError:
        embed_timestamp = None

    embed = discord.Embed(
        title="X Comment Redraw" if is_redraw else "X Comment Draw",
        description=description,
        url=post_url,
        color=0xFEE75C if is_redraw else 0x57F287,
        timestamp=embed_timestamp,
    )
    for index, winner in enumerate(draw.winners, start=1):
        if winner.username:
            winner_label = f"@{_x_draw_text(winner.username, 50)}"
        elif winner.name:
            winner_label = _x_draw_text(winner.name, 80)
        else:
            winner_label = f"X user {winner.author_id}"
        comment_url = f"https://x.com/i/web/status/{winner.comment_id}"
        embed.add_field(
            name=f"{index}. {winner_label}",
            value=(
                f"“{_x_draw_text(winner.text, 320)}”\n"
                f"[View comment]({comment_url})"
            ),
            inline=False,
        )

    embed.set_footer(
        text=(
            f"Draw ID: {draw.draw_id} • "
            f"Candidate SHA-256: {draw.candidate_hash}"
        )
    )
    return embed


def _x_draw_record(
    draw: x_comment_raffle.XCommentDraw,
    interaction: discord.Interaction,
    *,
    is_redraw: bool,
    redraw_reason: str | None = None,
) -> dict[str, object]:
    drawn_at = datetime.fromisoformat(draw.drawn_at_utc.replace("Z", "+00:00"))
    return {
        "draw_id": draw.draw_id,
        "post_id": draw.post_id,
        "is_redraw": is_redraw,
        "winner_count": draw.winner_count,
        "unique_authors": draw.unique_authors,
        "original_author_id": draw.original_author_id,
        "eligible_comment_count": draw.eligible_comment_count,
        "unique_author_count": draw.unique_author_count,
        "candidate_comment_ids": list(draw.candidate_comment_ids),
        "selected_comment_ids": list(draw.selected_comment_ids),
        "candidate_hash": draw.candidate_hash,
        "result": draw.to_dict(),
        "requested_by_discord_id": str(interaction.user.id),
        "requested_by_discord_username": str(interaction.user),
        "guild_id": str(interaction.guild.id),
        "redraw_reason": redraw_reason,
        "created_at": int(drawn_at.timestamp()),
    }


async def _load_saved_x_draw(post_id: str):
    stored = await database.get_latest_x_comment_draw(post_id)
    if not stored:
        return None, None
    return stored, x_comment_raffle.XCommentDraw.from_dict(stored["result"])


@tree.command(
    name="pick-x-comments",
    description="Privately select random direct replies under an X post",
)
@discord.app_commands.describe(
    post="X post ID or full X post URL",
    winner_count="Number of comments to select (default 2, maximum 10)",
    unique_authors="Give every X account only one raffle entry",
)
@discord.app_commands.guild_only()
async def pick_x_comments_cmd(
    interaction: discord.Interaction,
    post: str,
    winner_count: int = 2,
    unique_authors: bool = True,
):
    if not await require_export_command_role(interaction):
        return

    if not 1 <= winner_count <= 10:
        await interaction.response.send_message(
            "`winner_count` must be between 1 and 10.",
            ephemeral=True,
        )
        return

    try:
        post_id = x_comment_raffle.parse_x_post_id(post)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    try:
        stored, saved_draw = await _load_saved_x_draw(post_id)
    except Exception as exc:
        print(f"Could not load saved X draw for {post_id}: {exc}")
        await interaction.followup.send(
            "The draw audit database is unavailable. No raffle was performed.",
            ephemeral=True,
        )
        return

    if stored and saved_draw:
        await interaction.followup.send(
            embed=build_x_comment_draw_embed(
                saved_draw,
                reused=True,
                is_redraw=bool(stored["is_redraw"]),
                redraw_reason=stored.get("redraw_reason"),
                option_mismatch=(
                    saved_draw.winner_count != winner_count
                    or saved_draw.unique_authors != unique_authors
                ),
            ),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return

    try:
        draw = await x_comment_raffle.run_x_comment_draw(
            bearer_token=X_BEARER_TOKEN,
            post_id=post_id,
            winner_count=winner_count,
            unique_authors=unique_authors,
            max_replies=X_RAFFLE_MAX_REPLIES,
        )
    except x_comment_raffle.XCommentRaffleError as exc:
        await interaction.followup.send(
            f"X comment draw stopped: {exc}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return

    try:
        stored = await database.save_x_comment_draw(
            _x_draw_record(draw, interaction, is_redraw=False)
        )
        if not stored:
            raise RuntimeError("The saved draw could not be read back.")
        canonical_draw = x_comment_raffle.XCommentDraw.from_dict(stored["result"])
    except Exception as exc:
        print(f"Could not save X draw {draw.draw_id}: {exc}")
        await interaction.followup.send(
            "The winners were selected but could not be saved, so they were not "
            "revealed. No auditable draw was completed.",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        embed=build_x_comment_draw_embed(
            canonical_draw,
            reused=canonical_draw.draw_id != draw.draw_id,
        ),
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


@tree.command(
    name="redraw-x-comments",
    description="Auditably redraw the saved winners for an X post",
)
@discord.app_commands.describe(
    post="X post ID or full X post URL",
    reason="Required audit reason for replacing the current winners",
)
@discord.app_commands.guild_only()
async def redraw_x_comments_cmd(
    interaction: discord.Interaction,
    post: str,
    reason: str,
):
    if not await require_export_command_role(interaction):
        return

    permissions = getattr(interaction.user, "guild_permissions", None)
    if not permissions or not permissions.manage_guild:
        await interaction.response.send_message(
            "You also need the **Manage Server** permission to redraw X winners.",
            ephemeral=True,
        )
        return

    reason = " ".join((reason or "").split())
    if not 3 <= len(reason) <= 300:
        await interaction.response.send_message(
            "The redraw reason must be between 3 and 300 characters.",
            ephemeral=True,
        )
        return

    try:
        post_id = x_comment_raffle.parse_x_post_id(post)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    try:
        stored, current_draw = await _load_saved_x_draw(post_id)
    except Exception as exc:
        print(f"Could not load X draw for redraw of {post_id}: {exc}")
        await interaction.followup.send(
            "The draw audit database is unavailable. No redraw was performed.",
            ephemeral=True,
        )
        return
    if not stored or not current_draw:
        await interaction.followup.send(
            "No saved draw exists for this post. Run `/pick-x-comments` first.",
            ephemeral=True,
        )
        return

    try:
        redraw = await x_comment_raffle.run_x_comment_draw(
            bearer_token=X_BEARER_TOKEN,
            post_id=post_id,
            winner_count=current_draw.winner_count,
            unique_authors=current_draw.unique_authors,
            max_replies=X_RAFFLE_MAX_REPLIES,
        )
    except x_comment_raffle.XCommentRaffleError as exc:
        await interaction.followup.send(
            f"X comment redraw stopped: {exc}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return

    try:
        saved_redraw = await database.save_x_comment_draw(
            _x_draw_record(
                redraw,
                interaction,
                is_redraw=True,
                redraw_reason=reason,
            )
        )
        if not saved_redraw:
            raise RuntimeError("The saved redraw could not be read back.")
        canonical_redraw = x_comment_raffle.XCommentDraw.from_dict(
            saved_redraw["result"]
        )
    except Exception as exc:
        print(f"Could not save X redraw {redraw.draw_id}: {exc}")
        await interaction.followup.send(
            "The redraw could not be saved, so its winners were not revealed.",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        embed=build_x_comment_draw_embed(
            canonical_redraw,
            is_redraw=True,
            redraw_reason=reason,
        ),
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


@tree.command(
    name="audit-messages",
    description="Export messages and randomly select unique users from an editable date range",
)
@discord.app_commands.describe(
    start="Inclusive local start: YYYY-MM-DD HH:MM or DD/MM/YYYY HH:MM",
    end="Inclusive local end: YYYY-MM-DD HH:MM or DD/MM/YYYY HH:MM",
    timezone_name="IANA timezone, for example Europe/Warsaw",
    winner_count="Unique users to select (default 5, maximum 25)",
    channel="Channel to scan; omit to use the configured audit channel",
)
@discord.app_commands.guild_only()
async def audit_messages_cmd(
    interaction: discord.Interaction,
    start: str,
    end: str,
    timezone_name: str = AUDIT_TIMEZONE,
    winner_count: int = AUDIT_WINNER_COUNT,
    channel: discord.TextChannel | None = None,
):
    """Export every non-bot message in a range and raffle unique authors."""
    await _run_message_audit_command(
        interaction,
        start=start,
        end=end,
        timezone_name=timezone_name,
        winner_count=winner_count,
        channel=channel,
        default_channel_id=AUDIT_CHANNEL_ID,
        image_only=False,
    )


@tree.command(
    name="audit-image-senders",
    description="Export image posts and randomly select unique senders from an editable date range",
)
@discord.app_commands.describe(
    start="Inclusive local start: YYYY-MM-DD HH:MM or DD/MM/YYYY HH:MM",
    end="Inclusive local end: YYYY-MM-DD HH:MM or DD/MM/YYYY HH:MM",
    timezone_name="IANA timezone, for example Europe/Warsaw",
    winner_count="Unique image senders to select (default 5, maximum 25)",
    channel="Channel to scan; omit to use the configured image-audit channel",
)
@discord.app_commands.guild_only()
async def audit_image_senders_cmd(
    interaction: discord.Interaction,
    start: str,
    end: str,
    timezone_name: str = AUDIT_TIMEZONE,
    winner_count: int = AUDIT_WINNER_COUNT,
    channel: discord.TextChannel | None = None,
):
    """Export messages with image attachments and raffle their unique authors."""
    await _run_message_audit_command(
        interaction,
        start=start,
        end=end,
        timezone_name=timezone_name,
        winner_count=winner_count,
        channel=channel,
        default_channel_id=IMAGE_AUDIT_CHANNEL_ID,
        image_only=True,
    )

@tree.command(name="exportchannelcontributors", description="Export contributor nicknames from a channel")
@discord.app_commands.describe(
    channel="Channel to scan; defaults to the current channel",
    days="Days of history to scan; 0 scans all readable history",
)
@discord.app_commands.guild_only()
async def exportchannelcontributors_cmd(
    interaction: discord.Interaction,
    channel: discord.TextChannel | None = None,
    days: int = 0,
):
    if not await require_export_command_role(interaction):
        return

    if days < 0:
        await interaction.response.send_message(
            "Days must be 0 or higher.",
            ephemeral=True,
        )
        return

    target_channel = channel or interaction.channel
    target_channel_id = getattr(target_channel, "id", None)
    target_channel_guild = getattr(target_channel, "guild", None)
    if (
        target_channel is None
        or target_channel_id is None
        or not hasattr(target_channel, "history")
        or getattr(target_channel_guild, "id", None) != interaction.guild.id
    ):
        await interaction.response.send_message(
            "I can only export contributors from a readable channel in this server.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    exported_at = datetime.now(timezone.utc)
    after = None if days == 0 else exported_at - timedelta(days=days)
    range_text = "all readable history" if days == 0 else f"the last {days} day{'s' if days != 1 else ''}"

    try:
        csv_bytes, stats = await build_channel_contributors_csv(
            interaction.guild,
            target_channel,
            after,
        )
    except discord.Forbidden:
        await interaction.followup.send(
            "I need permission to read message history and fetch members for this export.",
            ephemeral=True,
        )
        return
    except discord.HTTPException as exc:
        await interaction.followup.send(
            f"Discord rejected the channel contributor export: {exc}",
            ephemeral=True,
        )
        return

    range_slug = "all_history" if days == 0 else f"last_{days}d"
    file = discord.File(
        io.BytesIO(csv_bytes),
        filename=(
            f"channel_contributors_{target_channel_id}_{range_slug}_"
            f"{exported_at.strftime('%Y%m%d_%H%M%S')}.csv"
        ),
    )
    channel_mention = getattr(target_channel, "mention", f"<#{target_channel_id}>")
    await interaction.followup.send(
        (
            f"Contributor nicknames in {channel_mention} from {range_text}: "
            f"{stats['total_users']}\n"
            f"Currently in guild: {stats['in_guild']}\n"
            f"No longer in guild: {stats['left_guild']}\n"
            f"Member lookups failed: {stats['lookup_failed']}\n"
            f"Messages scanned: {stats['scanned_messages']}"
        ),
        file=file,
        ephemeral=True,
    )

@tree.command(name="trialevel", description="Post the Tria tree level animation")
@discord.app_commands.describe(
    level="Level number to display",
    member="Member to feature in the animation message",
)
async def trialevel_cmd(
    interaction: discord.Interaction,
    level: int = 10,
    member: discord.Member | None = None,
):
    if level < 1:
        await interaction.response.send_message(
            "Level must be 1 or higher.",
            ephemeral=True,
        )
        return

    if not os.path.exists(TRIA_ANIMATION_PATH):
        await interaction.response.send_message(
            "The Tria animation asset is missing. Expected `assets/tria-tree-grow.gif`.",
            ephemeral=True,
        )
        return

    target = member or interaction.user
    embed = build_tria_level_embed(_display_name(target), level)
    file = discord.File(TRIA_ANIMATION_PATH, filename=TRIA_ANIMATION_FILE_NAME)

    await interaction.response.send_message(
        embed=embed,
        file=file,
    )

@tree.command(name="xstatus", description="Show your linked X account status")
async def xstatus_cmd(interaction: discord.Interaction):
    await database.upsert_user_identity(str(interaction.user.id), str(interaction.user))
    obj = await link_get(str(interaction.user.id))
    if not obj:
        await interaction.response.send_message(
            "You have not linked X yet. Use `/getmycard` and press **Connect X Account**.",
            ephemeral=True,
        )
        return

    verify_mention = slash_cmd_mention("verify")
    username = (obj.get("x_username") or "").strip()
    display_name = (obj.get("x_name") or username or "X user").strip()
    layout = build_linked_profile_layout(
        display_name,
        username,
        None,
        verified=bool(obj.get("verified")),
        verified_type=obj.get("verified_type"),
        footer_text=f"Use {verify_mention} in the server to continue verification.",
    )

    await interaction.response.send_message(view=layout, ephemeral=True)

@tree.command(name="xunlink", description="Unlink your X account")
async def xunlink_cmd(interaction: discord.Interaction):
    await database.upsert_user_identity(str(interaction.user.id), str(interaction.user))
    removed = await link_delete(str(interaction.user.id))
    remove_profile_assets(str(interaction.user.id))
    await interaction.response.send_message("✅ Unlinked." if removed else "You were not linked.", ephemeral=True)

@tree.command(name="verify", description="Upload a screenshot for verification (ephemeral)")
@discord.app_commands.describe(image="Upload a screenshot (PNG/JPG)")
async def verify_cmd(interaction: discord.Interaction, image: discord.Attachment):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
        return

    if not _require_verify_channel(interaction):
        await interaction.response.send_message(
            "Please use `/verify` in the designated verification channel.",
            ephemeral=True
        )
        return

    if not (image.content_type and image.content_type.startswith("image/")):
        await interaction.response.send_message("Please upload a valid image file.", ephemeral=True)
        return

    await database.upsert_user_identity(str(interaction.user.id), str(interaction.user))

    x_link = await link_get(str(interaction.user.id))
    if not x_link:
        link = await create_signed_start_link(str(interaction.user.id))
        layout = build_link_layout(link)

        await interaction.response.send_message(
            view=layout,
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    try:
        image_bytes = await image.read()

        async with OCR_SEMAPHORE:
            loop = asyncio.get_event_loop()
            ocr_started = time.perf_counter()
            results = await loop.run_in_executor(None, run_ocr, image_bytes)
            print(f"OCR finished in {time.perf_counter() - ocr_started:.2f}s for user {interaction.user.id}")

        project = classify_project(results)

        score_val = None
        if project == "Wallchain":
            score_val = extract_wallchain_score(results)
        elif project == "Kaito":
            score_val = extract_kaito_score(results)
        elif project == "Xeet":
            score_val = extract_xeet_score(results)
        elif project == "Cookie":
            score_val = extract_cookie_score(results)
        elif project == "Mindoshare":
            score_val = extract_mindoshare_score(results)
        else:
            score_val = (
                extract_mindoshare_score(results)
                or extract_wallchain_score(results)
                or extract_kaito_score(results)
            )

        handle_error = None
        required_handle = _normalize_handle(x_link.get("x_username") or "")
        if score_val:
            if not required_handle:
                handle_error = "Your linked X account is missing a username. Please reconnect X and try again."
            else:
                detected_handles = extract_handles(results)
                if required_handle not in detected_handles:
                    if detected_handles:
                        shown_handles = ", ".join(f"@{handle}" for handle in detected_handles[:3])
                        if len(detected_handles) > 3:
                            shown_handles += ", ..."
                        handle_error = (
                            f"Found {shown_handles} in image, but your linked account is @{required_handle}"
                        )
                    else:
                        handle_error = (
                            f"Could not detect your linked X handle @{required_handle} in the image."
                        )

        result = VerificationResult(score_val, project, handle_match_error=handle_error)

        role_note = None
        if result.role_name and not result.handle_match_error:
            ok, msg = await assign_tier_role(interaction.user, result.role_name)
            if not ok:
                role_note = msg

        await database.log_result(
            discord_id=str(interaction.user.id),
            discord_username=str(interaction.user),
            guild_id=str(interaction.guild.id),
            project=project,
            score=str(score_val) if score_val else None,
            role_assigned=result.role_name
        )

        x_username = (x_link.get("x_username") or "").strip()
        profile_card_url = None
        followup_kwargs = {
            "ephemeral": True,
        }
        should_attach_profile_card = bool(result.detected_score) and not result.handle_match_error
        if should_attach_profile_card:
            card_tier = resolve_profile_card_tier(result)
            x_display_name = (x_link.get("x_name") or x_username or interaction.user.display_name).strip()
            profile_image_url = (x_link.get("profile_image_url") or "").strip() or None
            if profile_image_url:
                try:
                    await _ensure_cached_linked_profile_avatar(str(interaction.user.id), profile_image_url)
                except Exception as exc:
                    print(f"Failed to refresh linked profile avatar during verify: {exc}")

            profile_card_path = ensure_profile_card(
                str(interaction.user.id),
                x_display_name,
                x_username or interaction.user.display_name,
                card_tier=card_tier,
                verified=bool(x_link.get("verified")),
                verified_type=x_link.get("verified_type"),
            )

            if profile_card_path and os.path.exists(profile_card_path):
                profile_card_url = f"attachment://{CARD_ATTACHMENT_NAME}"
                followup_kwargs["file"] = discord.File(profile_card_path, filename=CARD_ATTACHMENT_NAME)

        result_layout = build_result_layout(
            interaction.user,
            x_link,
            result,
            role_note,
            profile_card_url,
        )
        followup_kwargs["view"] = result_layout

        await interaction.followup.send(**followup_kwargs)

    except Exception as e:
        await interaction.followup.send(f"❌ Verification failed: {e}", ephemeral=True)

# -----------------------------
# Events
# -----------------------------
@client.event
async def on_message(message: discord.Message):
    await member_welcome_relay.handle_message(message)
    await support_panel.handle_message(message)
    if client.intents.message_content:
        await maybe_delete_duplicate_believer_x_proof(message)

@client.event
async def on_message_edit(before: discord.Message, after: discord.Message):
    if client.intents.message_content:
        await maybe_delete_duplicate_believer_x_proof(after)

@client.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    await region_week.handle_reaction(client, payload, added=True)

@client.event
async def on_raw_reaction_remove(payload: discord.RawReactionActionEvent):
    await region_week.handle_reaction(client, payload, added=False)

@client.event
async def on_ready():
    global PERSISTENT_VIEWS_REGISTERED

    print(f"Logged in as {client.user} (ID: {client.user.id})")
    if not client.intents.message_content:
        print(
            "Message Content Intent is disabled: slash commands, Forest Trail and "
            "system welcomes remain available; proof checks, duplicate-proof "
            "moderation and content/image audits or link exports are unavailable."
        )
    await database.init_db()
    print("Database initialized.")

    if not PERSISTENT_VIEWS_REGISTERED:
        client.add_view(FAQView())
        client.add_view(LegacyFAQView())
        client.add_view(BelieverCampaignView())
        client.add_view(ForestTrailView())
        PERSISTENT_VIEWS_REGISTERED = True
        print("Persistent views registered.")

    try:
        if DISCORD_GUILD_ID:
            guild_obj = discord.Object(id=DISCORD_GUILD_ID)
            tree.copy_global_to(guild=guild_obj)
            synced = await tree.sync(guild=guild_obj)
            print(f"Slash commands synced to guild {DISCORD_GUILD_ID}.")
        else:
            synced = await sync_global_commands(tree, client)
            print("Slash commands synced globally (may take time to appear).")

        SYNCED_COMMANDS.clear()
        for cmd in synced:
            SYNCED_COMMANDS[cmd.name] = cmd

        print("Cached slash command mentions:", ", ".join(SYNCED_COMMANDS.keys()))

    except Exception as e:
        print(f"Failed to sync slash commands: {e}")

# -----------------------------
# Main
# -----------------------------
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("Error: DISCORD_TOKEN is not set in config/env.")
    elif not X_CLIENT_ID or not X_REDIRECT_URI:
        print("Error: X_CLIENT_ID / X_REDIRECT_URI missing. Add them to config/env.")
    else:
        client.run(DISCORD_TOKEN)
