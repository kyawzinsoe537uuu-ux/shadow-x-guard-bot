import os
import re
import asyncio
from collections import deque
from flask import Flask
from threading import Thread

from pyrogram import Client, filters
from pyrogram.types import Message, ChatPermissions, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import FloodWait, UserAdminInvalid, ChatAdminRequired
from pytgcalls import PyTgCalls, idle
from pytgcalls.types import MediaStream, AudioQuality, VideoQuality

# ==========================================
# 1. CONFIG & CREDENTIALS
# ==========================================
API_ID = int(os.environ.get("API_ID", "34670606"))
API_HASH = os.environ.get("API_HASH", "f5f74f49d9de27e7ab09aa8f65404d31")
OWNER_ID = int(os.environ.get("OWNER_ID", "7397344200"))
# Replace with real @BotFather token (format: 123456789:ABCdef...)
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_REAL_BOT_TOKEN_FROM_BOTFATHER")

# Assistant account session string (for VC audio/video & reading channel media)
SESSION_STRING = os.environ.get("SESSION_STRING", "")
# Optional: Song/Video Channel ID (e.g. -1001234567890)
SONG_CHANNEL_ID = int(os.environ.get("SONG_CHANNEL_ID", "0"))

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

START_TEXT = """❖ Fracking Gways ❖

မင်္ဂလာပါ 𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 ခင်ဗျာ။ ✨

ကျွန်တော်သည် သင့် Group များကို လုံခြုံမှု၊ စည်းစနစ်ကျမှုနှင့် အဆင့်မြင့် ထိန်းချုပ်မှုများ ပေးစွမ်းနိုင်သော Elite Group Guard Bot ဖြစ်ပါသည်။

- ကိုယ်တိုင် စိတ်ကြိုက်ပြင်နိုင်သော Welcome / Leave / Banner
- Anti-Link, Anti-Spam, Anti-18+ & Anti-RP Lock နဲ့ဆိုင်တာအကုန် Ban ပေးပါတယ်
- Admin-Only လူခေါ်စနစ် (/all, @all)
- VC မှာပဲ သီချင်း/ဇာတ်ကား ဖွင့် + စကားပြော Mute/Unmute + မြန်မာ Auto-Reply

❤️ အသုံးပြုပေးသည့်အတွက် အထူးကျေးဇူးတင်ပါသည်။"""

# ==========================================
# 2. WEB KEEP-ALIVE (FOR RENDER)
# ==========================================
web_app = Flask(__name__)

@web_app.route("/")
def home():
    return "SHADOW X - Elite Group Guard & VC Active", 200

def run_web():
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host="0.0.0.0", port=port)

# ==========================================
# 3. CLIENTS SETUP
# ==========================================
bot = Client(
    "shadow_x_guard_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workdir=DOWNLOAD_DIR,
)

userbot = Client(
    "shadow_x_vc_userbot",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    workdir=DOWNLOAD_DIR,
)

call_py = PyTgCalls(userbot)

# ==========================================
# 4. STATE & SETTINGS
# ==========================================
group_settings = {}
queues = {}
saved_media = {}
spam_tracker = {}

DEFAULT_LOCKS = {"link", "spam", "porn", "rp"}

BURMESE_REPLIES = {
    "မင်္ဂလာပါ": "မင်္ဂလာပါ ခင်ဗျာ။ 𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 အသင့်ရှိနေပါတယ် ✨",
    "ဟိုင်း": "ဟိုင်း ခင်ဗျာ။ ဘာကူညီပေးရမလဲဗျ။",
    "hi": "ဟိုင်း ခင်ဗျာ။ 𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 မှ ကြိုဆိုပါတယ်။",
    "hello": "Hello ခင်ဗျာ။ ဘာလိုအပ်ပါသလဲ။",
    "ဘာလုပ်နေလဲ": "Group ထဲက စည်းကမ်းနဲ့ VC ကို စောင့်ကြည့်နေပါတယ်ဗျ။",
    "သီချင်းဖွင့်": "Audio/Video ဖိုင်ကို Reply လုပ်ပြီး `/play` (သို့) `/vplay` ခေါ်ကြည့်ပါဗျ။",
    "ကျေးဇူးတင်တယ်": "အထူးကျေးဇူးတင်ပါတယ် ခင်ဗျာ ❤️",
}

LINK_PATTERN = re.compile(r"(https?://|t\.me/|telegram\.me/|www\.)", re.IGNORECASE)
ADULT_PATTERN = re.compile(r"\b(18\+|porn|xxx|sex|nsfw|onlyfans|nude|လိုး|ဖာ|ညစ်ညမ်း)\b", re.IGNORECASE)
RP_PATTERN = re.compile(r"(\*[^*]+\*|/me\b|\brp\b|\broleplay\b)", re.IGNORECASE)

def get_gcfg(chat_id: int) -> dict:
    if chat_id not in group_settings:
        group_settings[chat_id] = {
            "welcome": "ကြိုဆိုပါတယ် {mention}! **{chat}** ထဲကို ပျော်ရွှင်စွာ ပါဝင်လိုက်ပါ။",
            "leave": "နှုတ်ဆက်ပါတယ် **{name}**၊ နောက်လည်း ပြန်လာခဲ့ပါဦး။",
            "banner": None,
            "locks": set(DEFAULT_LOCKS),
            "auto_reply": True,
        }
    return group_settings[chat_id]

def get_qstate(chat_id: int) -> dict:
    if chat_id not in queues:
        queues[chat_id] = {"queue": deque(), "current": None}
    return queues[chat_id]

def clean_file(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

async def is_admin(chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator") or str(member.status).endswith(("ADMINISTRATOR", "OWNER"))
    except Exception:
        return False

async def resolve_target_user(client: Client, message: Message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user
    if len(message.command) >= 2:
        arg = message.command[1].strip()
        try:
            if arg.isdigit():
                return await client.get_users(int(arg))
            return await client.get_users(arg.lstrip("@"))
        except Exception:
            return None
    return None

# ==========================================
# 5. START & BANNER / WELCOME / LEAVE
# ==========================================
@bot.on_message(filters.command("start") & filters.private)
async def start_pm(_, message: Message):
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Group ထဲ ထည့်ရန်", url=f"https://t.me/{bot.me.username}?startgroup=true")],
        [InlineKeyboardButton("📖 Commands", callback_data="show_cmds")],
    ])
    await message.reply_text(START_TEXT, reply_markup=buttons)

@bot.on_callback_query(filters.regex("^show_cmds$"))
async def show_cmds_cb(_, cq):
    text = (
        "**𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 Commands**\n\n"
        "**Guard & Moderation:**\n"
        "• `/lock <link|spam|porn|rp|all>` & `/unlock <type|all>`\n"
        "• `/ban` (Reply / Username / ID)\n"
        "• `/mute` & `/unmute` (Group chat mute/unmute)\n"
        "• `/all` or `@all` (Admin-only tag all)\n\n"
        "**Welcome / Leave / Banner:**\n"
        "• `/setwelcome <text>` (use `{mention}`, `{name}`, `{chat}`)\n"
        "• `/setleave <text>` (use `{name}`, `{chat}`)\n"
        "• `/setbanner` (Reply to a photo)\n\n"
        "**VC Audio / Video & Call Mute:**\n"
        "• `/play` (Reply to audio/video/link/saved name)\n"
        "• `/vplay` (Reply to video/link/saved name for VC video)\n"
        "• `/vcmute` & `/vcunmute` (Reply to user to mute/unmute in Voice Chat)\n"
        "• `/skip`, `/stop`, `/queue`\n"
        "• `/savemedia <name>` (Reply to audio/video)\n"
        "• `/autoreply <on|off>`"
    )
    await cq.message.reply_text(text)
    await cq.answer()

@bot.on_message(filters.command("setwelcome") & filters.group)
async def set_welcome_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ အသုံးပြုနိုင်ပါသည်။")
    if len(message.command) < 2:
        return await message.reply_text("ဥပမာ- `/setwelcome မင်္ဂလာပါ {mention}၊ {chat} မှ ကြိုဆိုပါတယ်`")
    cfg = get_gcfg(message.chat.id)
    cfg["welcome"] = message.text.split(None, 1)[1].strip()
    await message.reply_text("Welcome message ပြင်ပြီးပါပြီ။")

@bot.on_message(filters.command("setleave") & filters.group)
async def set_leave_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ အသုံးပြုနိုင်ပါသည်။")
    if len(message.command) < 2:
        return await message.reply_text("ဥပမာ- `/setleave နှုတ်ဆက်ပါတယ် {name}`")
    cfg = get_gcfg(message.chat.id)
    cfg["leave"] = message.text.split(None, 1)[1].strip()
    await message.reply_text("Leave message ပြင်ပြီးပါပြီ။")

@bot.on_message(filters.command("setbanner") & filters.group & filters.reply)
async def set_banner_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ အသုံးပြုနိုင်ပါသည်။")
    if not message.reply_to_message.photo:
        return await message.reply_text("ပုံ (Photo) တစ်ပုံကို Reply လုပ်ပြီး `/setbanner` ခေါ်ပါ။")
    cfg = get_gcfg(message.chat.id)
    cfg["banner"] = message.reply_to_message.photo.file_id
    await message.reply_text("Group Banner သိမ်းပြီးပါပြီ။")

@bot.on_message(filters.new_chat_members)
async def on_new_members(_, message: Message):
    cfg = get_gcfg(message.chat.id)
    for u in message.new_chat_members:
        text = cfg["welcome"].format(
            mention=u.mention,
            name=u.first_name or "Member",
            chat=message.chat.title or "Group",
        )
        if cfg.get("banner"):
            await message.reply_photo(cfg["banner"], caption=text)
        else:
            await message.reply_text(text)

@bot.on_message(filters.left_chat_member)
async def on_left_member(_, message: Message):
    u = message.left_chat_member
    if not u:
        return
    cfg = get_gcfg(message.chat.id)
    text = cfg["leave"].format(
        name=u.first_name or "Member",
        chat=message.chat.title or "Group",
    )
    await message.reply_text(text)

# ==========================================
# 6. ANTI-LINK, ANTI-SPAM, ANTI-18+, ANTI-RP (BAN)
# ==========================================
@bot.on_message(filters.command("lock") & filters.group)
async def lock_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ အသုံးပြုနိုင်ပါသည်။")
    if len(message.command) < 2:
        return await message.reply_text("Lock type ရွေးပါ: `link`, `spam`, `porn`, `rp`, `all`")
    t = message.command[1].lower()
    cfg = get_gcfg(message.chat.id)
    if t == "all":
        cfg["locks"] = set(DEFAULT_LOCKS)
    elif t in DEFAULT_LOCKS:
        cfg["locks"].add(t)
    else:
        return await message.reply_text("မမှန်ကန်သော Lock type ဖြစ်ပါသည်။ (`link`, `spam`, `porn`, `rp`, `all`)")
    await message.reply_text(f"🔒 Lock active: `{', '.join(sorted(cfg['locks']))}`")

@bot.on_message(filters.command("unlock") & filters.group)
async def unlock_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ အသုံးပြုနိုင်ပါသည်။")
    if len(message.command) < 2:
        return await message.reply_text("Unlock type ရွေးပါ: `link`, `spam`, `porn`, `rp`, `all`")
    t = message.command[1].lower()
    cfg = get_gcfg(message.chat.id)
    if t == "all":
        cfg["locks"].clear()
    else:
        cfg["locks"].discard(t)
    await message.reply_text(f"🔓 Current locks: `{', '.join(sorted(cfg['locks'])) or 'None'}`")

async def ban_guard_user(chat_id: int, user_id: int, reason: str, msg: Message):
    try:
        await msg.delete()
    except Exception:
        pass
    try:
        await bot.ban_chat_member(chat_id, user_id)
        await bot.send_message(chat_id, f"🚫 **𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 Guard Ban**\nUser ID: `{user_id}`\nReason: **{reason}**")
    except (UserAdminInvalid, ChatAdminRequired):
        pass
    except Exception:
        pass

# ==========================================
# 7. CHAT MUTE/UNMUTE, BAN & ADMIN-ONLY /all (@all)
# ==========================================
@bot.on_message(filters.command("ban") & filters.group)
async def ban_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ Ban နိုင်ပါသည်။")
    target = await resolve_target_user(bot, message)
    if not target:
        return await message.reply_text("Ban လုပ်မည့်သူကို Reply လုပ်ပါ သို့မဟုတ် Username/ID ထည့်ပါ။")
    try:
        await bot.ban_chat_member(message.chat.id, target.id)
        await message.reply_text(f"🚫 Ban ပြီးပါပြီ — {target.mention}")
    except Exception as e:
        await message.reply_text(f"Ban မရပါ: `{e}`")

@bot.on_message(filters.command("mute") & filters.group)
async def mute_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ Mute လုပ်နိုင်ပါသည်။")
    target = await resolve_target_user(bot, message)
    if not target:
        return await message.reply_text("Mute လုပ်မည့်သူကို Reply လုပ်ပါ သို့မဟုတ် Username/ID ထည့်ပါ။")
    try:
        await bot.restrict_chat_member(message.chat.id, target.id, ChatPermissions())
        await message.reply_text(f"🔇 Chat Mute ပြီးပါပြီ — {target.mention}")
    except Exception as e:
        await message.reply_text(f"Mute မရပါ: `{e}`")

@bot.on_message(filters.command("unmute") & filters.group)
async def unmute_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ Unmute လုပ်နိုင်ပါသည်။")
    target = await resolve_target_user(bot, message)
    if not target:
        return await message.reply_text("Unmute လုပ်မည့်သူကို Reply လုပ်ပါ သို့မဟုတ် Username/ID ထည့်ပါ။")
    try:
        await bot.restrict_chat_member(
            message.chat.id,
            target.id,
            ChatPermissions(
                can_send_messages=True,
                can_send_media_messages=True,
                can_send_other_messages=True,
                can_add_web_page_previews=True,
            ),
        )
        await message.reply_text(f"🔊 Chat Unmute ပြီးပါပြီ — {target.mention}")
    except Exception as e:
        await message.reply_text(f"Unmute မရပါ: `{e}`")

@bot.on_message(filters.group & (filters.command("all") | filters.regex(r"^@all\b", re.IGNORECASE)))
async def tag_all_cmd(_, message: Message):
    if not message.from_user or not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ `/all` (@all) ခေါ်ခွင့်ရှိပါသည်။")

    extra = ""
    if message.text:
        parts = message.text.split(None, 1)
        if len(parts) == 2:
            extra = f"\n\n{parts[1].strip()}"

    mentions = []
    async for m in bot.get_chat_members(message.chat.id):
        if m.user and not m.user.is_bot and not m.user.is_deleted:
            mentions.append(m.user.mention)

    if not mentions:
        return await message.reply_text("Mention လုပ်ရန် Member မတွေ့ပါ။")

    chunk_size = 5
    for i in range(0, len(mentions), chunk_size):
        chunk = " ".join(mentions[i : i + chunk_size])
        await message.reply_text(f"📣 **𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 Call All**{extra}\n{chunk}")
        await asyncio.sleep(1.5)

# ==========================================
# 8. VC AUDIO / VIDEO & VC MUTE / UNMUTE
# ==========================================
def parse_tg_link(text: str):
    text = text.strip()
    if "t.me/" not in text:
        return None, None
    parts = text.split("t.me/", 1)[1].split("?")[0].strip("/").split("/")
    if len(parts) >= 3 and parts[0] == "c":
        try:
            return int(f"-100{parts[1]}"), int(parts[2])
        except ValueError:
            return None, None
    elif len(parts) >= 2:
        try:
            return parts[0], int(parts[1])
        except ValueError:
            return None, None
    return None, None

async def extract_media_track(msg: Message, video: bool = False):
    if not msg:
        return None
    media = (msg.video or msg.document) if video else (msg.audio or msg.voice or msg.video or msg.document)
    if not media:
        return None

    file_name = getattr(media, "file_name", None) or (f"vid_{msg.id}.mp4" if video else f"aud_{msg.id}.mp3")
    title = getattr(media, "title", None) or os.path.splitext(file_name)[0]
    target_path = os.path.join(DOWNLOAD_DIR, f"{msg.chat.id}_{msg.id}_{file_name}")
    downloaded = await userbot.download_media(msg, file_name=target_path)
    if not downloaded or not os.path.exists(downloaded):
        return None

    return {
        "title": title,
        "file_path": downloaded,
        "video": video,
        "auto_delete": True,
    }

async def start_vc_stream(chat_id: int, track: dict, status_msg: Message | None = None):
    qstate = get_qstate(chat_id)
    qstate["current"] = track

    if track.get("video"):
        stream = MediaStream(
            track["file_path"],
            audio_parameters=AudioQuality.HIGH,
            video_parameters=VideoQuality.HD_720p,
        )
    else:
        stream = MediaStream(
            track["file_path"],
            audio_parameters=AudioQuality.HIGH,
        )

    try:
        await call_py.play(chat_id, stream)
    except Exception:
        await call_py.join_group_call(chat_id, stream)

    mode_label = "Video VC" if track.get("video") else "Audio VC"
    text = (
        f"**𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 — Now Playing ({mode_label})**\n\n"
        f"**Title:** `{track['title']}`\n"
        f"**Requested by:** {track.get('by', 'Member')}"
    )
    if status_msg:
        try:
            await status_msg.edit_text(text)
        except Exception:
            await bot.send_message(chat_id, text)
    else:
        await bot.send_message(chat_id, text)

async def next_vc_track(chat_id: int):
    qstate = get_qstate(chat_id)
    prev = qstate.get("current")
    if prev and prev.get("auto_delete"):
        clean_file(prev.get("file_path"))

    if qstate["queue"]:
        nxt = qstate["queue"].popleft()
        await start_vc_stream(chat_id, nxt)
    else:
        qstate["current"] = None
        try:
            await call_py.leave_call(chat_id)
        except Exception:
            pass

@call_py.on_update()
async def on_vc_update(_, update):
    name = type(update).__name__
    if "StreamEnded" in name or "CallEnded" in name:
        chat_id = getattr(update, "chat_id", None)
        if chat_id:
            await next_vc_track(chat_id)

@bot.on_message(filters.command("savemedia") & filters.group & filters.reply)
async def save_media_cmd(_, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("ဥပမာ- `/savemedia ထားခဲ့`")
    title = " ".join(message.command[1:]).strip()
    key = title.lower()
    replied = message.reply_to_message
    is_vid = bool(replied.video)
    status = await message.reply_text("Media သိမ်းနေပါသည်...")
    try:
        if SONG_CHANNEL_ID:
            copied = await replied.copy(SONG_CHANNEL_ID)
            saved_media[key] = {"title": title, "chat_id": SONG_CHANNEL_ID, "msg_id": copied.id, "video": is_vid}
        else:
            trk = await extract_media_track(replied, video=is_vid)
            if not trk:
                return await status.edit_text("Audio/Video ဖိုင် မတွေ့ပါ။")
            trk["auto_delete"] = False
            trk["title"] = title
            saved_media[key] = trk
        await status.edit_text(f"သိမ်းပြီးပါပြီ — `{title}`")
    except Exception as e:
        await status.edit_text(f"Error: `{e}`")

async def handle_play_request(message: Message, video_mode: bool):
    chat_id = message.chat.id
    qstate = get_qstate(chat_id)
    status = await message.reply_text("VC Media ပြင်ဆင်နေပါသည်...")
    requester = message.from_user.mention if message.from_user else "Member"
    track = None

    try:
        if message.reply_to_message:
            track = await extract_media_track(message.reply_to_message, video=video_mode)
            if not track:
                return await status.edit_text("Reply လုပ်ထားသော message တွင် သက်ဆိုင်ရာ media ဖိုင် မရှိပါ။")
        elif len(message.command) >= 2:
            query = " ".join(message.command[1:]).strip()
            tg_chat, tg_msg = parse_tg_link(query)
            if tg_chat is not None and tg_msg is not None:
                fetched = await userbot.get_messages(tg_chat, tg_msg)
                track = await extract_media_track(fetched, video=video_mode)
            else:
                item = saved_media.get(query.lower())
                if item:
                    if "file_path" in item and os.path.exists(item["file_path"]):
                        track = dict(item)
                        track["auto_delete"] = False
                        track["video"] = video_mode or item.get("video", False)
                    elif "chat_id" in item and "msg_id" in item:
                        fetched = await userbot.get_messages(item["chat_id"], item["msg_id"])
                        track = await extract_media_track(fetched, video=video_mode or item.get("video", False))
                        if track:
                            track["title"] = item["title"]

            if not track:
                return await status.edit_text("Audio/Video ဖိုင်ကို Reply လုပ်ပါ၊ Telegram link ထည့်ပါ၊ သို့မဟုတ် `/savemedia` ဖြင့် သိမ်းထားသောအမည် ရိုက်ပါ။")
        else:
            return await status.edit_text("Audio/Video ဖိုင်ကို Reply လုပ်ပြီး ခေါ်ပါ။")

        track["by"] = requester
        if qstate["current"] is None:
            await start_vc_stream(chat_id, track, status_msg=status)
        else:
            qstate["queue"].append(track)
            await status.edit_text(f"Queue (#{len(qstate['queue'])}) ထဲ ထည့်ပြီးပါပြီ — `{track['title']}`")
    except FloodWait as e:
        await asyncio.sleep(e.value)
        await status.edit_text("Rate limit ဖြစ်သွားပါသည်၊ ထပ်ကြိုးစားပါ။")
    except Exception as e:
        await status.edit_text(f"Error: `{e}`")

@bot.on_message(filters.command("play") & filters.group)
async def play_audio_cmd(_, message: Message):
    await handle_play_request(message, video_mode=False)

@bot.on_message(filters.command("vplay") & filters.group)
async def play_video_cmd(_, message: Message):
    await handle_play_request(message, video_mode=True)

@bot.on_message(filters.command("skip") & filters.group)
async def skip_vc_cmd(_, message: Message):
    await message.reply_text("⏭ Skipping...")
    await next_vc_track(message.chat.id)

@bot.on_message(filters.command("stop") & filters.group)
async def stop_vc_cmd(_, message: Message):
    chat_id = message.chat.id
    qstate = get_qstate(chat_id)
    if qstate.get("current") and qstate["current"].get("auto_delete"):
        clean_file(qstate["current"].get("file_path"))
    for itm in qstate["queue"]:
        if itm.get("auto_delete"):
            clean_file(itm.get("file_path"))
    qstate["queue"].clear()
    qstate["current"] = None
    try:
        await call_py.leave_call(chat_id)
    except Exception:
        pass
    await message.reply_text("⏹ VC ရပ်ပြီး ထွက်လိုက်ပါပြီ။")

@bot.on_message(filters.command("vcmute") & filters.group)
async def vc_mute_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ VC Mute လုပ်နိုင်ပါသည်။")
    target = await resolve_target_user(bot, message)
    if not target:
        return await message.reply_text("VC ထဲ Mute လုပ်မည့်သူကို Reply လုပ်ပါ သို့မဟုတ် Username/ID ထည့်ပါ။")
    try:
        await call_py.mute_participant(message.chat.id, target.id)
        await message.reply_text(f"🔇 VC Mute ပြီးပါပြီ — {target.mention}")
    except Exception as e:
        await message.reply_text(f"VC Mute မရပါ: `{e}`")

@bot.on_message(filters.command("vcunmute") & filters.group)
async def vc_unmute_cmd(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ VC Unmute လုပ်နိုင်ပါသည်။")
    target = await resolve_target_user(bot, message)
    if not target:
        return await message.reply_text("VC ထဲ Unmute လုပ်မည့်သူကို Reply လုပ်ပါ သို့မဟုတ် Username/ID ထည့်ပါ။")
    try:
        await call_py.unmute_participant(message.chat.id, target.id)
        await message.reply_text(f"🔊 VC Unmute ပြီးပါပြီ — {target.mention}")
    except Exception as e:
        await message.reply_text(f"VC Unmute မရပါ: `{e}`")

# ==========================================
# 9. GUARD SCANNER & BURMESE AUTO-REPLY
# ==========================================
@bot.on_message(filters.command("autoreply") & filters.group)
async def autoreply_toggle(_, message: Message):
    if not await is_admin(message.chat.id, message.from_user.id):
        return await message.reply_text("Admin များသာ ပြင်နိုင်ပါသည်။")
    cfg = get_gcfg(message.chat.id)
    if len(message.command) >= 2 and message.command[1].lower() in ("on", "off"):
        cfg["auto_reply"] = (message.command[1].lower() == "on")
    else:
        cfg["auto_reply"] = not cfg["auto_reply"]
    await message.reply_text(f"Burmese Auto-Reply: `{'ON' if cfg['auto_reply'] else 'OFF'}`")

@bot.on_message(filters.group & ~filters.service)
async def group_guard_and_reply(_, message: Message):
    if not message.from_user or message.from_user.is_bot:
        return
    if message.text and message.text.startswith("/"):
        return

    chat_id = message.chat.id
    user_id = message.from_user.id
    cfg = get_gcfg(chat_id)
    locks = cfg.get("locks", set())
    text = (message.text or message.caption or "").strip()

    if not await is_admin(chat_id, user_id):
        if "link" in locks and (LINK_PATTERN.search(text) or message.forward_from_chat):
            return await ban_guard_user(chat_id, user_id, "Anti-Link Lock", message)

        if "porn" in locks and (ADULT_PATTERN.search(text) or message.porn):
            return await ban_guard_user(chat_id, user_id, "Anti-18+ Lock", message)

        if "rp" in locks and RP_PATTERN.search(text):
            return await ban_guard_user(chat_id, user_id, "Anti-RP Lock", message)

        if "spam" in locks:
            now = asyncio.get_event_loop().time()
            dq = spam_tracker.setdefault((chat_id, user_id), deque(maxlen=6))
            dq.append(now)
            if len(dq) >= 5 and (dq[-1] - dq[0]) <= 4.0:
                dq.clear()
                return await ban_guard_user(chat_id, user_id, "Anti-Spam Lock", message)

    if cfg.get("auto_reply") and text:
        low = text.lower()
        for key, reply_txt in BURMESE_REPLIES.items():
            if key in text or key in low:
                await message.reply_text(reply_txt)
                break

# ==========================================
# 10. STARTUP
# ==========================================
async def main():
    Thread(target=run_web, daemon=True).start()
    await bot.start()
    if SESSION_STRING:
        await userbot.start()
        await call_py.start()
    print("𝐒𝐇𝐀𝐃𝐎𝐖 𝕏 Guard & VC bot is running...")
    await idle()
    await bot.stop()
    if SESSION_STRING:
        await userbot.stop()

if __name__ == "__main__":
    asyncio.run(main())
