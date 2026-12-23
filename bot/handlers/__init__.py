from aiogram import Router

from bot.handlers.group import router as group_router
from bot.handlers.start import router as start_router
from bot.handlers.moderation import router as moderation_router
from bot.handlers.security import router as security_router
from bot.handlers.commands import router as commands_router
from bot.handlers.daily_phrases import router as daily_phrases_router 
from bot.handlers.ai_chat import router as ai_chat_router
from bot.handlers.custom_replies import router as custom_replies_router
from bot.handlers.userbot_controls import router as userbot_controls_router

main_router = Router()
main_router.include_router(group_router)
main_router.include_router(start_router)
main_router.include_router(moderation_router)
main_router.include_router(security_router)
main_router.include_router(commands_router)
main_router.include_router(daily_phrases_router)
main_router.include_router(ai_chat_router)
main_router.include_router(custom_replies_router)
main_router.include_router(userbot_controls_router)