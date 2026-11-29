# Join-Request Force-Sub Tracker + Instant Force-Sub Prompt Auto-Delete on Join!

from pyrogram import Client, enums
from pyrogram.types import ChatJoinRequest, ChatMemberUpdated

from helper.database import db
from helper.utils import FSUB_PROMPT_MSGS, clear_tracked_prompts, normalize_fsub_channels


@Client.on_chat_join_request()
async def on_join_request(client: Client, req: ChatJoinRequest) -> None:
    if not req.chat or not req.from_user:
        return
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    if any(c["id"] == req.chat.id for c in channels):
        await db.add_join_request(req.chat.id, req.from_user.id)
        if db.get_settings().get("fsub_auto_delete", True):
            await clear_tracked_prompts(client, FSUB_PROMPT_MSGS, req.from_user.id)


@Client.on_chat_member_updated()
async def on_member_joined(client: Client, update: ChatMemberUpdated) -> None:
    if not update.chat or not update.new_chat_member or not update.new_chat_member.user:
        return
    if update.new_chat_member.status not in (
        enums.ChatMemberStatus.MEMBER,
        enums.ChatMemberStatus.ADMINISTRATOR,
        enums.ChatMemberStatus.OWNER,
    ):
        return
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    if any(c["id"] == update.chat.id for c in channels):
        if db.get_settings().get("fsub_auto_delete", True):
            await clear_tracked_prompts(
                client, FSUB_PROMPT_MSGS, update.new_chat_member.user.id
            )
