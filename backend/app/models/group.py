from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # وضعیت گروه
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    history_imported: Mapped[bool] = mapped_column(Boolean, default=False)
    join_dates_imported: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    history_imported_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    history_scan_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # رابطه با تنظیمات
    settings: Mapped["GroupSettings"] = relationship(
        "GroupSettings", back_populates="group", uselist=False, cascade="all, delete-orphan"
    )


class GroupSettings(Base):
    __tablename__ = "group_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), unique=True)
    # ========== خوش‌آمدگویی ==========
    welcome_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    welcome_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    welcome_delete_after: Mapped[int] = mapped_column(Integer, default=0)  # ثانیه (۰ = حذف نشه)

    # ========== خداحافظی ==========
    goodbye_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    goodbye_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ========== کپچا ==========
    captcha_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    captcha_timeout: Mapped[int] = mapped_column(Integer, default=120)  # ثانیه
    captcha_type: Mapped[str] = mapped_column(String(30), default="button")  # button | math

    # ========== ضد اسپم و فلود ==========
    antispam_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    antiflood_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    antiflood_limit: Mapped[int] = mapped_column(Integer, default=5)      # تعداد پیام
    antiflood_interval: Mapped[int] = mapped_column(Integer, default=10)  # در چند ثانیه

    # ========== قفل محتوا ==========
    lock_links: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_forwards: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_photos: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_videos: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_voices: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_stickers: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_gifs: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_documents: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_games: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_inline: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_reactions: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_polls: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_all: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_locations: Mapped[bool] = mapped_column(Boolean, default=False)
    lock_music: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    lock_messages: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false") 
    lock_ids: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    # ========== سیستم امتیاز و سطح ==========
    points_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_points_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_points_phrase: Mapped[str] = mapped_column(String(200), default="امتیاز روزانه")
    daily_points_amount: Mapped[int] = mapped_column(Integer, default=10)
    daily_points_reset_hours: Mapped[int] = mapped_column(Integer, default=24)
    daily_points_phrases: Mapped[str] = mapped_column(Text, default="امتیاز روزانه|10")
    daily_points_reward_message: Mapped[str] = mapped_column(Text, default="🎯 شما {amount} امتیاز گرفتید! امتیاز کل: {points}")
    manual_points_message: Mapped[str] = mapped_column(
        Text,
        default="✅ {amount} امتیاز {action} برای {name}.\nامتیاز فعلی: {points}",
    )
    manual_points_admin_ids: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    level_names: Mapped[str] = mapped_column(Text, default="تازه وارد,اشرار,شر اعظم,تابو شکن,عاصی,رادیکال,فامیل,ساواکی")
    level_thresholds: Mapped[str] = mapped_column(String(200), default="0,125,250,375,500,625,750,1000")
    personal_stats_template: Mapped[str] = mapped_column(Text, default="📊 آمار شما\n💬 پیام‌ها: {message_count}\n🏅 امتیازها: {points}\n🏆 سطح: {level}")
    points_leaderboard_template: Mapped[str] = mapped_column(Text, default="🏆 رتبه‌بندی امتیازات\n━━━━━━━━━━━━━━\n\n{leaderboard}")
    group_leaderboard_template: Mapped[str] = mapped_column(Text, default="📊 رتبه‌بندی فعالیت گروه\n━━━━━━━━━━━━━━\n\n{leaderboard}")

    # تنظیمات قابل کنترل سطح
    level_max_score: Mapped[int] = mapped_column(Integer, default=1000)
    level_points_cap: Mapped[int] = mapped_column(Integer, default=1000)
    level_messages_cap: Mapped[int] = mapped_column(Integer, default=50000)
    level_points_weight: Mapped[int] = mapped_column(Integer, default=50)

    # ========== سیستم اخطار ==========
    warn_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    warn_limit: Mapped[int] = mapped_column(Integer, default=3)
    warn_action: Mapped[str] = mapped_column(String(20), default="mute")  # mute | kick | ban

    # ========== دستورات ریپلای ==========
    reply_commands_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    reply_warn_command: Mapped[str] = mapped_column(String(50), default="اخطار")
    reply_mute_command: Mapped[str] = mapped_column(String(50), default="سکوت")
    reply_unmute_command: Mapped[str] = mapped_column(String(50), default="رفع سکوت")
    reply_kick_command: Mapped[str] = mapped_column(String(50), default="اخراج")
    reply_ban_command: Mapped[str] = mapped_column(Text, default="بن\nسیک\nban")
    reply_unban_command: Mapped[str] = mapped_column(String(50), default="رفع مسدودی")
    reply_ban_action: Mapped[str] = mapped_column(String(20), default="ban")
    reply_warn_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) اخطار دریافت کرد. اخطار: {warn_count}/{warn_limit}")
    reply_mute_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) سکوت شد.")
    reply_unmute_message: Mapped[str] = mapped_column(Text, default="سکوت کاربر ({mention}) رفع شد.")
    reply_kick_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) از گروه اخراج شد.")
    reply_ban_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) از گروه مسدود شد.")
    reply_unban_message: Mapped[str] = mapped_column(Text, default="مسدودی کاربر ({mention}) رفع شد.")
    reply_pardon_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) بخشیده شد و اخطارها صفر شد.")
    antiflood_mute_message: Mapped[str] = mapped_column(Text, default="کاربر ({mention}) به‌خاطر تکرار پیام‌ها به مدت {duration} سکوت شد.")

    # ========== سایر ==========
    rules_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    force_subscribe_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    force_subscribe_channel: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    custom_replies_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    custom_replies_prefix_match: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    custom_replies: Mapped[str] = mapped_column(Text, default="[]")

    # رابطه
    group: Mapped["Group"] = relationship("Group", back_populates="settings")
    
# ========== هوش مصنوعی ==========
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_group_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_only_reply: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    ai_daily_limit: Mapped[int] = mapped_column(Integer, default=20, server_default="20")
    ai_trigger_prefix: Mapped[str] = mapped_column(String(50), default="هوشمند")
    ai_system_prompt: Mapped[str] = mapped_column(Text, default="")
    ai_quota_message: Mapped[str] = mapped_column(Text, default="")
    ai_error_message: Mapped[str] = mapped_column(Text, default="")
    ai_rate_limit_message: Mapped[str] = mapped_column(
        Text,
        default="الان سهمیه سرویس هوش مصنوعی پر است. کمی بعد دوباره تلاش کن.",
    )

# ========== کردیت تحقیق ==========
    research_credits_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    research_daily_free: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    research_points_per_credit: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    research_no_credit_message: Mapped[str] = mapped_column(
        Text,
        default=(
            "کردیت تحقیق نداری.\n"
            "سهمیه رایگان روزانه: {free_left}/{free_daily}\n"
            "کردیت خریداری‌شده: {credits}\n"
            "برای تبدیل امتیاز: تبدیل کردیت"
        ),
    )
    research_convert_message: Mapped[str] = mapped_column(
        Text,
        default=(
            "✅ {credits} کردیت تحقیق اضافه شد.\n"
            "امتیاز کم‌شده: {points_spent}\n"
            "امتیاز باقی: {points}\n"
            "کردیت کل: {total_credits}"
        ),
    )
    research_balance_message: Mapped[str] = mapped_column(
        Text,
        default=(
            "📊 وضعیت کردیت تحقیق\n"
            "🆓 رایگان امروز: {free_left}/{free_daily}\n"
            "💳 کردیت خریداری‌شده: {credits}\n"
            "✨ قابل استفاده: {total}\n"
            "💱 هر کردیت = {points_per_credit} امتیاز\n"
            "تبدیل: تبدیل کردیت یا تبدیل کردیت 3"
        ),
    )