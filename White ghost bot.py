"""
╔══════════════════════════════════════════════════════════════╗
║                    REVIZE MC BOT                            ║
║                         v3.12                              ║
║                                                              ║
║  Разработчик: Гаврюша                                        ║
║  Модераторский бот для RevizeMC                             ║
╚══════════════════════════════════════════════════════════════╝
"""

import discord
from discord.ext import commands
from discord import app_commands
import json
import os
import asyncio
from datetime import datetime, timedelta
from typing import Optional

# ============================================================
# ⚙️ НАСТРОЙКИ БОТА
# ============================================================

TOKEN = "MTQ5NTc1MTQ1NjEzMTkwNzY4Ng.GzEC15.1tGPOHpfj2V9drP3Oo2rc9Vwv2VAoBlk_vdrIc"
GUILD_ID = 996648241825337425

# 🔑 АДМИНИСТРАТОРЫ (кто имеет доступ к админ-панели)
ADMIN_IDS = [
    799961350218580008,  # Гаврюша
    1027794169999138876,  # Админ 2
    548405132430409738,  # Админ 3
]

# 🔗 ССЫЛКИ НА КАРТИНКИ
APPLY_IMAGE_URL = "https://i.imgur.com/nEBLLs7.png"  # Ссылка для заявок
TICKET_IMAGE_URL = "https://i.imgur.com/TH3Snkg.png"  # Ссылка для тикетов

# 🔒 ПАРОЛЬ
ADMIN_PASSWORD = "2411"

# ⏰ НАСТРОЙКИ
PROBATION_DURATION_DAYS = 2
MIN_RATINGS_FOR_AVERAGE = 1

# ID ролей (только для админ-панели)
ROLES = {
    "helper": 1436910100001456309,      # 🤝 Хелпер
    "moderator": 1206908512484065300,   # 🛡️ Модератор
    "admin": 1523942886473990185,       # 👑 Администратор
}

# ID каналов
CHANNELS = {
    "applications": 1523980300726566992,
    "applications_log": 1523980860548845579,
    "tickets": 1523950217232252938,
    "mod_log": 1523980860548845579,
    "probation_log": 1523981229022777425,
    "admin_log": 1523980860548845579,
}

# ============================================================
# 📁 БАЗА ДАННЫХ
# ============================================================

DATA_FILE = "revize_mc_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "applications": [],
        "tickets": [],
        "helper_warnings": [],
        "verbal_warnings": [],
        "mod_actions": [],
        "closed_applications": [],
        "closed_tickets": [],
        "staff_ratings": {},
        "staff_stats": {},
        "ticket_assignments": {},
    }

def save_data(data_dict):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data_dict, f, ensure_ascii=False, indent=4)

data = load_data()

# ============================================================
# 🤖 ИНИЦИАЛИЗАЦИЯ БОТА
# ============================================================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ============================================================
# 🛠 ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

async def safe_send(
    interaction: discord.Interaction,
    content: str = None,
    embed: discord.Embed = None,
    ephemeral: bool = True,
    view: discord.ui.View = None
):
    try:
        kwargs = {}
        if content is not None:
            kwargs["content"] = content
        if embed is not None:
            kwargs["embed"] = embed
        if view is not None:
            kwargs["view"] = view
        kwargs["ephemeral"] = ephemeral

        if not interaction.response.is_done():
            await interaction.response.send_message(**kwargs)
        else:
            await interaction.followup.send(**kwargs)
    except (discord.NotFound, discord.HTTPException) as e:
        print(f"⚠️ Safe send error: {e}")
    except Exception as e:
        print(f"⚠️ Unexpected safe send error: {e}")

async def log_action(guild: discord.Guild, channel_id: int, embed: discord.Embed):
    channel = guild.get_channel(channel_id)
    if channel:
        try:
            await channel.send(embed=embed)
        except Exception as e:
            print(f"⚠️ Ошибка логирования: {e}")

def is_on_probation(user_id: int) -> bool:
    for app in data.get("applications", []):
        if app["user_id"] == user_id and app["status"] == "probation":
            probation_until = app.get("probation_until")
            if probation_until:
                until_date = datetime.fromisoformat(probation_until)
                if datetime.now() < until_date:
                    return True
    return False

def get_probation_end_date(user_id: int) -> Optional[str]:
    for app in data.get("applications", []):
        if app["user_id"] == user_id and app["status"] == "probation":
            probation_until = app.get("probation_until")
            if probation_until:
                until_date = datetime.fromisoformat(probation_until)
                return until_date.strftime("%d.%m.%Y")
    return None

async def log_admin_action(guild: discord.Guild, action: str, moderator: str, details: str):
    log_entry = {
        "action": action,
        "moderator": moderator,
        "details": details,
        "timestamp": datetime.now().isoformat()
    }
    data.get("mod_actions", []).append(log_entry)
    save_data(data)

    embed = discord.Embed(
        title=f"🛡️ ДЕЙСТВИЕ МОДЕРАЦИИ: {action}",
        description=details[:1000] if len(details) > 1000 else details,
        color=0xFFA000,
        timestamp=datetime.now()
    )
    embed.add_field(name="👤 Модератор", value=moderator, inline=True)
    await log_action(guild, CHANNELS["admin_log"], embed)

def get_ticket_category(guild: discord.Guild):
    category = guild.get_channel(CHANNELS["tickets"])
    if not category:
        category = discord.utils.get(guild.categories, name="🎫 ТИКЕТЫ")
        if not category:
            category = asyncio.run_coroutine_threadsafe(
                guild.create_category("🎫 ТИКЕТЫ"),
                bot.loop
            ).result()
    return category

def get_staff_rating(user_id: int) -> dict:
    ratings = data.get("staff_ratings", {})
    uid = str(user_id)

    if uid not in ratings:
        return {"total_ratings": 0, "sum_ratings": 0, "average": 0, "display_rating": 0}

    stats = ratings[uid]
    if stats["total_ratings"] == 0:
        return {"total_ratings": 0, "sum_ratings": 0, "average": 0, "display_rating": 0}

    avg = stats["sum_ratings"] / stats["total_ratings"]

    if stats["total_ratings"] < MIN_RATINGS_FOR_AVERAGE:
        return {
            "total_ratings": stats["total_ratings"],
            "sum_ratings": stats["sum_ratings"],
            "average": avg,
            "display_rating": 0
        }

    return {
        "total_ratings": stats["total_ratings"],
        "sum_ratings": stats["sum_ratings"],
        "average": round(avg, 1),
        "display_rating": round(avg, 1)
    }

def get_staff_stats(user_id: int) -> dict:
    stats = data.get("staff_stats", {})
    if str(user_id) not in stats:
        return {"tickets_solved": 0, "strict_warnings": 0, "verbal_warnings": 0}
    return stats[str(user_id)]

def update_staff_stats(user_id: int, field: str, value: int = 1):
    if "staff_stats" not in data:
        data["staff_stats"] = {}

    uid = str(user_id)
    if uid not in data["staff_stats"]:
        data["staff_stats"][uid] = {"tickets_solved": 0, "strict_warnings": 0, "verbal_warnings": 0}

    if field in data["staff_stats"][uid]:
        data["staff_stats"][uid][field] += value

    save_data(data)

def reset_all_stats():
    """Полный сброс всей статистики персонала"""
    data["staff_ratings"] = {}
    data["staff_stats"] = {}
    data["helper_warnings"] = []
    data["verbal_warnings"] = []
    data["mod_actions"] = []
    save_data(data)

# ============================================================
# 🎯 СОБЫТИЯ БОТА
# ============================================================

@bot.event
async def on_ready():
    print(f"""
╔═══════════════════════════════════════════════╗
║              REVIZE MC BOT v3.12             ║
║           Разработчик: Гаврюша <3            ║
║                                              ║
║              Бот запущен: {bot.user}          ║
║              Сервер: RevizeMC                ║
╚═══════════════════════════════════════════════╝
    """)

    guild = bot.get_guild(GUILD_ID)
    if guild:
        try:
            synced = await bot.tree.sync(guild=guild)
            print(f"📡 Синхронизировано команд: {len(synced)}")
        except Exception as e:
            print(f"❌ Ошибка синхронизации: {e}")

        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="за порядком в RevizeMC"
            ),
            status=discord.Status.dnd
        )

@bot.event
async def on_member_join(member: discord.Member):
    pass

# ============================================================
# 🔒 АДМИН-ПАНЕЛЬ С НАВИГАЦИЕЙ
# ============================================================

class AdminPanelModal(discord.ui.Modal, title="🔒 ВХОД В АДМИН-ПАНЕЛЬ"):
    password = discord.ui.TextInput(
        label="Введите пароль",
        placeholder="Введите пароль для доступа...",
        style=discord.TextStyle.short,
        required=True,
        max_length=10
    )

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, embed=discord.Embed(
                title="❌ ДОСТУП ЗАПРЕЩЁН",
                description="У вас нет доступа к админ-панели.",
                color=0xFF0000
            ))
            return

        if self.password.value != ADMIN_PASSWORD:
            await safe_send(interaction, embed=discord.Embed(
                title="❌ НЕВЕРНЫЙ ПАРОЛЬ",
                description="Доступ запрещён.",
                color=0xFF0000
            ))
            return

        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        view = MainAdminView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

# ---- ГЛАВНОЕ МЕНЮ ----
class MainAdminView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="📋 Заявки", style=discord.ButtonStyle.primary, custom_id="main_apps", emoji="📋", row=0)
    async def apps_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="📋 УПРАВЛЕНИЕ ЗАЯВКАМИ",
            description="Выберите действие:",
            color=0x00D4FF
        )
        view = ApplicationsView()
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="🎫 Тикеты", style=discord.ButtonStyle.primary, custom_id="main_tickets", emoji="🎫", row=0)
    async def tickets_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="🎫 УПРАВЛЕНИЕ ТИКЕТАМИ",
            description="Выберите действие:",
            color=0x9C27B0
        )
        view = TicketsView()
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="👤 Персонал", style=discord.ButtonStyle.primary, custom_id="main_staff", emoji="👤", row=0)
    async def staff_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="👤 УПРАВЛЕНИЕ ПЕРСОНАЛОМ",
            description="Выберите действие:",
            color=0x00FF00
        )
        view = StaffView()
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="⚖️ Выговоры", style=discord.ButtonStyle.primary, custom_id="main_warnings", emoji="⚖️", row=1)
    async def warnings_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="⚖️ УПРАВЛЕНИЕ ВЫГОВОРАМИ",
            description="Выберите действие:",
            color=0xFFA000
        )
        view = WarningsView()
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="📊 Статистика", style=discord.ButtonStyle.primary, custom_id="main_stats", emoji="📊", row=1)
    async def stats_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="📊 СТАТИСТИКА ПЕРСОНАЛА",
            description="Полная статистика всех сотрудников:",
            color=0x9C27B0
        )
        view = StatsView()
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="🔄 Сброс статистики", style=discord.ButtonStyle.danger, custom_id="main_reset_stats", emoji="🔄", row=2)
    async def reset_stats(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = ResetStatsModal()
        await interaction.response.send_modal(modal)

# ---- РАЗДЕЛ ЗАЯВОК ----
class ApplicationsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="📋 Активные заявки", style=discord.ButtonStyle.success, custom_id="app_active", emoji="📋", row=0)
    async def active_apps(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        pending_apps = [a for a in data.get("applications", []) if a["status"] == "pending"]
        embed = discord.Embed(title="📋 АКТИВНЫЕ ЗАЯВКИ", color=0x00D4FF, timestamp=datetime.now())
        embed.add_field(name="Всего", value=str(len(pending_apps)), inline=True)
        if pending_apps:
            app_list = "\n".join([f"• <@{a['user_id']}> — {a['name']}" for a in pending_apps[:10]])
            embed.add_field(name="Список", value=app_list, inline=False)
        await interaction.response.edit_message(embed=embed, view=ApplicationsView())

    @discord.ui.button(label="⏳ Испытательный срок", style=discord.ButtonStyle.primary, custom_id="app_prob", emoji="⏳", row=0)
    async def probation_list(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        probation_users = [a for a in data.get("applications", []) if a["status"] == "probation"]
        if not probation_users:
            embed = discord.Embed(title="⏳ ИСП. СРОК", description="Нет пользователей.", color=0x9C27B0)
            await interaction.response.edit_message(embed=embed, view=ApplicationsView())
            return
        embed = discord.Embed(title="⏳ ПОЛЬЗОВАТЕЛИ НА ИСП. СРОКЕ", color=0x9C27B0, timestamp=datetime.now())
        for user in probation_users:
            end_date = get_probation_end_date(user["user_id"]) or "Неизвестно"
            embed.add_field(
                name=f"<@{user['user_id']}> — {user['name']}",
                value=f"**Окончание:** {end_date}",
                inline=False
            )
        await interaction.response.edit_message(embed=embed, view=ApplicationsView())

    @discord.ui.button(label="📁 Закрытые заявки", style=discord.ButtonStyle.secondary, custom_id="app_closed", emoji="📁", row=0)
    async def closed_apps(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        closed = data.get("closed_applications", [])[-10:]
        if not closed:
            embed = discord.Embed(title="📁 ЗАКРЫТЫЕ ЗАЯВКИ", description="Нет записей.", color=0x607D8B)
            await interaction.response.edit_message(embed=embed, view=ApplicationsView())
            return
        embed = discord.Embed(title="📁 ПОСЛЕДНИЕ 10 ЗАКРЫТЫХ ЗАЯВОК", color=0x607D8B, timestamp=datetime.now())
        for app in closed:
            embed.add_field(
                name=f"{app['user_name']}",
                value=f"**Статус:** {app['status']}\n**Дата:** {app['date']}",
                inline=False
            )
        await interaction.response.edit_message(embed=embed, view=ApplicationsView())

    @discord.ui.button(label="🔴 Экстренно закрыть", style=discord.ButtonStyle.danger, custom_id="app_emergency_close", emoji="🔴", row=1)
    async def emergency_close(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = EmergencyCloseModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="app_back", emoji="◀️", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        await interaction.response.edit_message(embed=embed, view=MainAdminView())

# ---- РАЗДЕЛ ТИКЕТОВ ----
class TicketsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="🎫 Активные тикеты", style=discord.ButtonStyle.primary, custom_id="tick_active", emoji="🎫", row=0)
    async def active_tickets(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        active_tickets = [t for t in data.get("tickets", []) if t["status"] == "open"]
        embed = discord.Embed(title="🎫 АКТИВНЫЕ ТИКЕТЫ", color=0x9C27B0, timestamp=datetime.now())
        embed.add_field(name="Всего", value=str(len(active_tickets)), inline=True)
        if active_tickets:
            ticket_list = "\n".join([
                f"• #{t['ticket_id']} — <@{t['user_id']}> — {t['subject'][:30]}"
                for t in active_tickets[:10]
            ])
            embed.add_field(name="Список", value=ticket_list, inline=False)
        await interaction.response.edit_message(embed=embed, view=TicketsView())

    @discord.ui.button(label="📁 Закрытые тикеты", style=discord.ButtonStyle.secondary, custom_id="tick_closed", emoji="📁", row=0)
    async def closed_tickets(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        closed = data.get("closed_tickets", [])[-10:]
        if not closed:
            embed = discord.Embed(title="📁 ЗАКРЫТЫЕ ТИКЕТЫ", description="Нет записей.", color=0x607D8B)
            await interaction.response.edit_message(embed=embed, view=TicketsView())
            return
        embed = discord.Embed(title="📁 ПОСЛЕДНИЕ 10 ЗАКРЫТЫХ ТИКЕТОВ", color=0x607D8B, timestamp=datetime.now())
        for ticket in closed:
            embed.add_field(
                name=f"#{ticket['ticket_id']} — {ticket['user_name']}",
                value=f"**Статус:** {ticket['status']}\n**Дата закрытия:** {ticket['date']}",
                inline=False
            )
        await interaction.response.edit_message(embed=embed, view=TicketsView())

    @discord.ui.button(label="🔒 Закрыть тикет", style=discord.ButtonStyle.danger, custom_id="tick_close", emoji="🔒", row=0)
    async def close_ticket_admin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = CloseTicketModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="tick_back", emoji="◀️", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        await interaction.response.edit_message(embed=embed, view=MainAdminView())

# ---- РАЗДЕЛ ПЕРСОНАЛА ----
class StaffView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="👤 Выдать роль", style=discord.ButtonStyle.success, custom_id="staff_add", emoji="👤", row=0)
    async def add_staff(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = AddStaffModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="🗑️ Снять с должности", style=discord.ButtonStyle.danger, custom_id="staff_remove", emoji="🗑️", row=0)
    async def remove_staff(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = RemoveStaffModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="⚡ Снять с исп. срока", style=discord.ButtonStyle.danger, custom_id="staff_unprob", emoji="⚡", row=0)
    async def remove_probation(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = RemoveProbationModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="staff_back", emoji="◀️", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        await interaction.response.edit_message(embed=embed, view=MainAdminView())

# ---- РАЗДЕЛ ВЫГОВОРОВ ----
class WarningsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="⚠️ Строгий выговор", style=discord.ButtonStyle.danger, custom_id="warn_strict", emoji="⚠️", row=0)
    async def strict_warning(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = StrictWarningModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="🗣 Устный выговор", style=discord.ButtonStyle.primary, custom_id="warn_verbal", emoji="🗣", row=0)
    async def verbal_warning(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        modal = VerbalWarningModal()
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="warn_back", emoji="◀️", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        await interaction.response.edit_message(embed=embed, view=MainAdminView())

# ---- РАЗДЕЛ СТАТИСТИКИ ----
class StatsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=600)

    @discord.ui.button(label="📊 Показать статистику", style=discord.ButtonStyle.success, custom_id="stats_show", emoji="📊", row=0)
    async def show_stats(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        embed = discord.Embed(
            title="📊 СТАТИСТИКА ПЕРСОНАЛА",
            color=0x9C27B0,
            timestamp=datetime.now()
        )

        guild = interaction.guild
        staff_members = []
        for role_name in ["trainee", "helper", "moderator", "admin"]:
            role_id = ROLES.get(role_name)
            if role_id:
                role = guild.get_role(role_id)
                if role:
                    staff_members.extend(role.members)

        staff_members = list(set(staff_members))

        if not staff_members:
            embed.description = "Нет сотрудников для отображения статистики."
            await interaction.response.edit_message(embed=embed, view=StatsView())
            return

        staff_data = []
        for member in staff_members:
            rating = get_staff_rating(member.id)
            stats = get_staff_stats(member.id)

            role_names = []
            for rn in ["trainee", "helper", "moderator", "admin"]:
                r_id = ROLES.get(rn)
                if r_id:
                    role = guild.get_role(r_id)
                    if role and role in member.roles:
                        role_names.append(role.name)

            staff_data.append({
                "member": member,
                "display_rating": rating["display_rating"],
                "average_rating": rating["average"],
                "total_ratings": rating["total_ratings"],
                "tickets_solved": stats["tickets_solved"],
                "strict_warnings": stats["strict_warnings"],
                "verbal_warnings": stats["verbal_warnings"],
                "roles": ", ".join(role_names) if role_names else "Нет роли"
            })

        staff_data.sort(key=lambda x: x["display_rating"], reverse=True)

        for i, data_item in enumerate(staff_data[:10], 1):
            member = data_item["member"]
            display_rating = data_item["display_rating"]
            total_ratings = data_item["total_ratings"]
            tickets = data_item["tickets_solved"]
            strict = data_item["strict_warnings"]
            verbal = data_item["verbal_warnings"]
            roles = data_item["roles"]

            if total_ratings >= MIN_RATINGS_FOR_AVERAGE:
                stars = "⭐" * int(display_rating) + "☆" * (5 - int(display_rating))
                rating_text = f"{display_rating}⭐ ({stars}) — {total_ratings} оценок"
            else:
                rating_text = f"⏳ Недостаточно оценок ({total_ratings}/{MIN_RATINGS_FOR_AVERAGE})"

            embed.add_field(
                name=f"{i}. {member.display_name}",
                value=(
                    f"**Роль:** {roles}\n"
                    f"**Рейтинг:** {rating_text}\n"
                    f"**📋 Решено тикетов:** {tickets}\n"
                    f"**🔴 Строгие:** {strict} | **🟢 Устные:** {verbal}"
                ),
                inline=False
            )

        await interaction.response.edit_message(embed=embed, view=StatsView())

    @discord.ui.button(label="◀️ Назад", style=discord.ButtonStyle.secondary, custom_id="stats_back", emoji="◀️", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔒 АДМИН-ПАНЕЛЬ REVIZE MC",
            description="Выберите раздел для управления:",
            color=0x2C3E50
        )
        await interaction.response.edit_message(embed=embed, view=MainAdminView())

# ============================================================
# МОДАЛЬНЫЕ ОКНА
# ============================================================

class ResetStatsModal(discord.ui.Modal, title="🔄 Сброс статистики"):
    confirm = discord.ui.TextInput(
        label="Введите 'СБРОС' для подтверждения",
        placeholder="Введите СБРОС",
        required=True,
        max_length=10
    )

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return

        if self.confirm.value.upper() != "СБРОС":
            await safe_send(interaction, "❌ Неверное подтверждение. Введите 'СБРОС'.")
            return

        reset_all_stats()
        await safe_send(interaction, embed=discord.Embed(
            title="🔄 СТАТИСТИКА СБРОШЕНА",
            description="Вся статистика персонала успешно сброшена.",
            color=0x00FF00,
            timestamp=datetime.now()
        ))
        await log_admin_action(interaction.guild, "СБРОС СТАТИСТИКИ", interaction.user.mention, "Вся статистика персонала сброшена")

class EmergencyCloseModal(discord.ui.Modal, title="🔴 Экстренное закрытие заявки"):
    user_id = discord.ui.TextInput(label="ID пользователя", placeholder="Discord ID", required=True, max_length=20)
    reason = discord.ui.TextInput(label="Причина закрытия", placeholder="Причина экстренного закрытия", required=True, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            user_id = int(self.user_id.value)
            member = interaction.guild.get_member(user_id)

            # Ищем заявку
            app_found = False
            channel_id = None

            for app in data.get("applications", []):
                if app["user_id"] == user_id and app["status"] == "pending":
                    app_found = True
                    app["status"] = "emergency_closed"
                    app["emergency_reason"] = self.reason.value

                    # Ищем канал заявки
                    for channel in interaction.guild.channels:
                        if channel.name.startswith(f"📋-{member.name if member else str(user_id)}"):
                            channel_id = channel.id
                            break
                    break

            if not app_found:
                await safe_send(interaction, "❌ Активная заявка не найдена.")
                return

            save_data(data)

            # Закрываем канал
            if channel_id:
                try:
                    ch = interaction.guild.get_channel(channel_id)
                    if ch:
                        embed = discord.Embed(
                            title="🔴 ЗАЯВКА ЭКСТРЕННО ЗАКРЫТА",
                            description=f"Заявка экстренно закрыта администратором {interaction.user.mention}.\nПричина: {self.reason.value}",
                            color=0xFF0000,
                            timestamp=datetime.now()
                        )
                        await ch.send(embed=embed)
                        await asyncio.sleep(5)
                        await ch.delete()
                except:
                    pass

            # Добавляем в закрытые заявки
            data["closed_applications"].append({
                "user_id": user_id,
                "user_name": member.name if member else f"ID:{user_id}",
                "status": f"Экстренно закрыта: {self.reason.value[:50]}",
                "date": datetime.now().strftime("%d.%m.%Y %H:%M")
            })
            save_data(data)

            await safe_send(interaction, f"✅ Заявка пользователя <@{user_id}> экстренно закрыта.")
            await log_admin_action(interaction.guild, "ЭКСТРЕННОЕ ЗАКРЫТИЕ ЗАЯВКИ", interaction.user.mention,
                                 f"User: <@{user_id}>\nПричина: {self.reason.value}")
        except ValueError:
            await safe_send(interaction, "❌ Неверный ID пользователя.")

class CloseTicketModal(discord.ui.Modal, title="🔒 Закрыть тикет"):
    ticket_id = discord.ui.TextInput(label="ID тикета", placeholder="Введите номер тикета", required=True, max_length=10)
    reason = discord.ui.TextInput(label="Причина закрытия", placeholder="Причина досрочного закрытия", required=True, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            ticket_id = int(self.ticket_id.value)
            ticket_found = False

            for ticket in data.get("tickets", []):
                if ticket["ticket_id"] == ticket_id and ticket["status"] == "open":
                    ticket_found = True
                    ticket["status"] = "closed"
                    ticket["closed_by"] = interaction.user.id
                    ticket["closed_at"] = datetime.now().isoformat()
                    ticket["close_reason"] = self.reason.value

                    channel = interaction.guild.get_channel(ticket["channel_id"])
                    if channel:
                        try:
                            embed = discord.Embed(
                                title="🔒 ТИКЕТ ЗАКРЫТ АДМИНИСТРАТОРОМ",
                                description=f"Тикет #{ticket_id} закрыт администратором {interaction.user.mention}.\nПричина: {self.reason.value}",
                                color=0x607D8B,
                                timestamp=datetime.now()
                            )
                            await channel.send(embed=embed)
                            await asyncio.sleep(5)
                            await channel.delete()
                        except:
                            pass

                    data["closed_tickets"].append({
                        "ticket_id": ticket_id,
                        "user_id": ticket["user_id"],
                        "user_name": ticket["user_name"],
                        "subject": ticket["subject"],
                        "status": f"Закрыт админом: {self.reason.value[:50]}",
                        "date": datetime.now().strftime("%d.%m.%Y %H:%M")
                    })
                    save_data(data)
                    break

            if not ticket_found:
                await safe_send(interaction, "❌ Тикет не найден или уже закрыт.")
                return

            await safe_send(interaction, f"✅ Тикет #{ticket_id} закрыт администратором.")
            await log_admin_action(interaction.guild, "ЗАКРЫТИЕ ТИКЕТА АДМИНИСТРАТОРОМ", interaction.user.mention,
                                 f"Тикет #{ticket_id}\nПричина: {self.reason.value}")
        except ValueError:
            await safe_send(interaction, "❌ Неверный ID тикета.")

class AddStaffModal(discord.ui.Modal, title="👤 Выдать роль персонала"):
    user_id = discord.ui.TextInput(label="ID пользователя", placeholder="Discord ID", required=True, max_length=20)
    role_choice = discord.ui.TextInput(
        label="Роль (helper/moderator/admin)",
        placeholder="Выберите: helper, moderator, admin",
        required=True,
        max_length=20
    )

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            member = interaction.guild.get_member(int(self.user_id.value))
            if not member:
                await safe_send(interaction, "❌ Пользователь не найден.")
                return

            role_map = {
                "helper": ROLES["helper"],
                "moderator": ROLES["moderator"],
                "admin": ROLES["admin"]
            }

            role_key = self.role_choice.value.lower().strip()
            if role_key not in role_map:
                await safe_send(interaction, "❌ Неверная роль. Доступно: helper, moderator, admin")
                return

            role = interaction.guild.get_role(role_map[role_key])
            if not role:
                await safe_send(interaction, "❌ Роль не найдена.")
                return

            await member.add_roles(role)

            role_names = {
                "helper": "Хелпер",
                "moderator": "Модератор",
                "admin": "Администратор"
            }

            await safe_send(interaction, f"✅ {member.mention} получил роль **{role_names[role_key]}**.")
            await log_admin_action(interaction.guild, f"ВЫДАЧА РОЛИ {role_names[role_key]}", interaction.user.mention,
                                 f"User: {member.mention}")
        except:
            await safe_send(interaction, "❌ Ошибка.")

class RemoveStaffModal(discord.ui.Modal, title="🗑️ Снять с должности"):
    user_id = discord.ui.TextInput(label="ID пользователя", placeholder="Discord ID", required=True, max_length=20)
    reason = discord.ui.TextInput(label="Причина снятия", placeholder="Причина снятия с должности", required=True, max_length=200)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            member = interaction.guild.get_member(int(self.user_id.value))
            if not member:
                await safe_send(interaction, "❌ Пользователь не найден.")
                return

            removed_roles = []
            for rn in ["helper", "moderator", "admin"]:
                r_id = ROLES.get(rn)
                if r_id:
                    role = interaction.guild.get_role(r_id)
                    if role and role in member.roles:
                        await member.remove_roles(role)
                        removed_roles.append(role.name)

            if not removed_roles:
                await safe_send(interaction, "❌ У пользователя нет ролей мод.состава.")
                return

            await safe_send(interaction, f"✅ {member.mention} снят с должности.\nСняты роли: {', '.join(removed_roles)}")
            await log_admin_action(interaction.guild, "СНЯТИЕ С ДОЛЖНОСТИ", interaction.user.mention,
                                 f"User: {member.mention}\nСняты роли: {', '.join(removed_roles)}\nПричина: {self.reason.value}")
        except:
            await safe_send(interaction, "❌ Ошибка.")

class StrictWarningModal(discord.ui.Modal, title="⚠️ Строгий выговор"):
    helper_id = discord.ui.TextInput(label="ID сотрудника", placeholder="Discord ID", required=True, max_length=20)
    reason = discord.ui.TextInput(label="Причина", placeholder="Причина строгого выговора", required=True, max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            member = interaction.guild.get_member(int(self.helper_id.value))
            if not member:
                await safe_send(interaction, "❌ Сотрудник не найден.")
                return

            warning_entry = {
                "helper_id": int(self.helper_id.value),
                "helper_name": member.name,
                "reason": self.reason.value,
                "moderator": interaction.user.id,
                "moderator_name": interaction.user.name,
                "timestamp": datetime.now().isoformat()
            }

            data["helper_warnings"].append(warning_entry)
            update_staff_stats(int(self.helper_id.value), "strict_warnings")
            save_data(data)

            embed = discord.Embed(
                title="⚠️ СТРОГИЙ ВЫГОВОР",
                description=f"Сотруднику {member.mention} вынесен строгий выговор.",
                color=0xFF0000,
                timestamp=datetime.now()
            )
            embed.add_field(name="Причина", value=self.reason.value)
            embed.add_field(name="Модератор", value=interaction.user.mention)

            await safe_send(interaction, embed=embed)

            try:
                await member.send(embed=discord.Embed(
                    title="⚠️ СТРОГИЙ ВЫГОВОР",
                    description=f"Вам вынесен строгий выговор на сервере RevizeMC.\nПричина: {self.reason.value}",
                    color=0xFF0000
                ))
            except:
                pass

        except:
            await safe_send(interaction, "❌ Ошибка.")

class VerbalWarningModal(discord.ui.Modal, title="🗣 Устный выговор"):
    helper_id = discord.ui.TextInput(label="ID сотрудника", placeholder="Discord ID", required=True, max_length=20)
    reason = discord.ui.TextInput(label="Причина", placeholder="Причина устного выговора", required=True, max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            member = interaction.guild.get_member(int(self.helper_id.value))
            if not member:
                await safe_send(interaction, "❌ Сотрудник не найден.")
                return

            warning_entry = {
                "helper_id": int(self.helper_id.value),
                "helper_name": member.name,
                "reason": self.reason.value,
                "moderator": interaction.user.id,
                "moderator_name": interaction.user.name,
                "timestamp": datetime.now().isoformat()
            }

            data["verbal_warnings"].append(warning_entry)
            update_staff_stats(int(self.helper_id.value), "verbal_warnings")
            save_data(data)

            embed = discord.Embed(
                title="🗣 УСТНЫЙ ВЫГОВОР",
                description=f"Сотруднику {member.mention} вынесен устный выговор.",
                color=0xFFA000,
                timestamp=datetime.now()
            )
            embed.add_field(name="Причина", value=self.reason.value)
            embed.add_field(name="Модератор", value=interaction.user.mention)

            await safe_send(interaction, embed=embed)

            try:
                await member.send(embed=discord.Embed(
                    title="🗣 УСТНЫЙ ВЫГОВОР",
                    description=f"Вам вынесен устный выговор на сервере RevizeMC.\nПричина: {self.reason.value}",
                    color=0xFFA000
                ))
            except:
                pass

        except:
            await safe_send(interaction, "❌ Ошибка.")

class RemoveProbationModal(discord.ui.Modal, title="⚡ Снять с испытательного срока"):
    user_id = discord.ui.TextInput(label="ID пользователя", placeholder="Discord ID", required=True, max_length=20)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id not in ADMIN_IDS:
            await safe_send(interaction, "❌ Доступ запрещён.")
            return
        try:
            member = interaction.guild.get_member(int(self.user_id.value))
            if not member:
                await safe_send(interaction, "❌ Пользователь не найден.")
                return

            for app in data.get("applications", []):
                if app["user_id"] == int(self.user_id.value) and app["status"] == "probation":
                    app["status"] = "accepted"
                    app["probation_until"] = None
            save_data(data)

            await safe_send(interaction, embed=discord.Embed(
                title="✅ СНЯТ С ИСП. СРОКА",
                description=f"{member.mention} досрочно снят с испытательного срока.",
                color=0x00FF00
            ))
        except:
            await safe_send(interaction, "❌ Ошибка.")

# ============================================================
# 📋 МЕНЮ ЗАЯВОК
# ============================================================

class ApplyMenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📋 Подать заявку", style=discord.ButtonStyle.primary, custom_id="apply_menu_button", emoji="📋")
    async def apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        for app in data.get("applications", []):
            if app["user_id"] == interaction.user.id and app["status"] == "pending":
                await safe_send(interaction, embed=discord.Embed(
                    title="❌ ЗАЯВКА УЖЕ СУЩЕСТВУЕТ",
                    description="Твоя заявка уже на рассмотрении.",
                    color=0xFF0000
                ))
                return
        modal = ApplicationModal()
        await interaction.response.send_modal(modal)

# ============================================================
# 🎫 МЕНЮ ТИКЕТОВ
# ============================================================

class TicketMenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🎫 Создать тикет", style=discord.ButtonStyle.primary, custom_id="ticket_menu_button", emoji="🎫")
    async def ticket_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = TicketModal()
        await interaction.response.send_modal(modal)

# ============================================================
# 📝 МОДАЛЬНЫЕ ФОРМЫ
# ============================================================

class ApplicationModal(discord.ui.Modal, title="📋 Заявка на вступление"):
    full_name = discord.ui.TextInput(label="1. Как зовут", placeholder="Иван Петров", required=True, max_length=100)
    game_id = discord.ui.TextInput(label="2. Ник в игре", placeholder="MC_Player", required=True, max_length=50)
    age = discord.ui.TextInput(label="3. Сколько лет", placeholder="18", required=True, max_length=3)
    server_time = discord.ui.TextInput(label="4. Сколько отыграли на сервере", placeholder="100 часов", required=True, max_length=50)
    experience = discord.ui.TextInput(label="5. Был ли опыт на других проектах", placeholder="Расскажите о своем опыте...", required=True, max_length=500)

    async def on_submit(self, interaction: discord.Interaction):
        for app in data.get("applications", []):
            if app["user_id"] == interaction.user.id and app["status"] == "pending":
                await safe_send(interaction, embed=discord.Embed(
                    title="❌ ЗАЯВКА УЖЕ СУЩЕСТВУЕТ",
                    color=0xFF0000
                ))
                return

        category = interaction.guild.get_channel(CHANNELS["applications"])
        if category:
            overwrites = {
                interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
                interaction.guild.me: discord.PermissionOverwrite(read_messages=True),
                interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            }
            for rn in ["moderator", "admin"]:
                role = interaction.guild.get_role(ROLES.get(rn))
                if role:
                    overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

            try:
                ch = await interaction.guild.create_text_channel(
                    name=f"📋-{interaction.user.name}",
                    category=category,
                    overwrites=overwrites
                )
            except:
                await safe_send(interaction, "❌ Ошибка создания канала.")
                return

            embed = discord.Embed(
                title="📋 НОВАЯ ЗАЯВКА",
                description=f"Заявитель: {interaction.user.mention}",
                color=0xE0F7FA,
                timestamp=datetime.now()
            )
            embed.add_field(name="1. Как зовут", value=self.full_name.value, inline=True)
            embed.add_field(name="2. Ник в игре", value=self.game_id.value, inline=True)
            embed.add_field(name="3. Сколько лет", value=self.age.value, inline=True)
            embed.add_field(name="4. Отыграно на сервере", value=self.server_time.value, inline=False)
            embed.add_field(name="5. Опыт на других проектах", value=self.experience.value, inline=False)
            if APPLY_IMAGE_URL:
                embed.set_image(url=APPLY_IMAGE_URL)

            view = ApplicationManageView(interaction.user.id, ch.id)
            await ch.send(content=f"||{interaction.user.mention}|| @here", embed=embed, view=view)

        data["applications"].append({
            "user_id": interaction.user.id,
            "name": self.full_name.value,
            "game_id": self.game_id.value,
            "age": self.age.value,
            "server_time": self.server_time.value,
            "experience": self.experience.value,
            "timestamp": datetime.now().isoformat(),
            "status": "pending"
        })
        save_data(data)

        try:
            await interaction.user.send(embed=discord.Embed(
                title="✅ ЗАЯВКА ОТПРАВЛЕНА",
                description="Ваша заявка на вступление в RevizeMC отправлена на рассмотрение.",
                color=0x00FF00
            ))
        except:
            pass
        await safe_send(interaction, embed=discord.Embed(
            title="✅ ЗАЯВКА ОТПРАВЛЕНА",
            color=0x00FF00
        ))

class TicketModal(discord.ui.Modal, title="🎫 Создание тикета"):
    subject = discord.ui.TextInput(label="Тема", placeholder="Кратко опишите проблему", required=True, max_length=100)
    description = discord.ui.TextInput(label="Описание", style=discord.TextStyle.paragraph, placeholder="Подробно опишите вашу проблему...", required=True, max_length=1000)

    async def on_submit(self, interaction: discord.Interaction):
        for ticket in data.get("tickets", []):
            if ticket["user_id"] == interaction.user.id and ticket["status"] == "open":
                await safe_send(interaction, embed=discord.Embed(
                    title="❌ У ВАС УЖЕ ЕСТЬ ТИКЕТ",
                    description="Закройте текущий тикет перед созданием нового.",
                    color=0xFF0000
                ))
                return

        category = get_ticket_category(interaction.guild)
        if not category:
            await safe_send(interaction, "❌ Ошибка: категория для тикетов не найдена.")
            return

        ticket_id = len(data.get("tickets", [])) + 1

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.guild.me: discord.PermissionOverwrite(read_messages=True),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }
        for rn in ["helper", "moderator", "admin"]:
            role = interaction.guild.get_role(ROLES.get(rn))
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        try:
            ch = await interaction.guild.create_text_channel(
                name=f"🎫-{interaction.user.name}",
                category=category,
                overwrites=overwrites
            )
        except:
            await safe_send(interaction, "❌ Ошибка создания канала тикета.")
            return

        embed = discord.Embed(
            title=f"🎫 ТИКЕТ #{ticket_id}",
            description=f"**Автор:** {interaction.user.mention}\n**Тема:** {self.subject.value}",
            color=0x9C27B0,
            timestamp=datetime.now()
        )
        embed.add_field(name="📝 Описание", value=self.description.value, inline=False)
        embed.add_field(name="👤 От кого", value=interaction.user.mention, inline=True)
        embed.add_field(name="📌 Тема обращения", value=self.subject.value, inline=True)
        if TICKET_IMAGE_URL:
            embed.set_image(url=TICKET_IMAGE_URL)

        view = TicketManageView(ticket_id, interaction.user.id, ch.id)
        await ch.send(content=f"||{interaction.user.mention}|| @here", embed=embed, view=view)

        data["tickets"].append({
            "ticket_id": ticket_id,
            "user_id": interaction.user.id,
            "user_name": interaction.user.name,
            "subject": self.subject.value,
            "description": self.description.value,
            "timestamp": datetime.now().isoformat(),
            "status": "open",
            "channel_id": ch.id,
            "assigned_to": None
        })
        save_data(data)

        await safe_send(interaction, embed=discord.Embed(
            title="✅ ТИКЕТ СОЗДАН",
            description=f"Ваш тикет #{ticket_id} создан.\nПерейдите в канал {ch.mention}.",
            color=0x00FF00
        ))

# ============================================================
# 🎛 УПРАВЛЕНИЕ ТИКЕТАМИ
# ============================================================

class TicketManageView(discord.ui.View):
    def __init__(self, ticket_id, user_id, channel_id):
        super().__init__(timeout=None)
        self.ticket_id = ticket_id
        self.user_id = user_id
        self.channel_id = channel_id

    @discord.ui.button(label="📋 Взять на рассмотрение", style=discord.ButtonStyle.success, custom_id="ticket_take", emoji="📋")
    async def take_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        is_staff = False
        for role_name in ["helper", "moderator", "admin"]:
            role_id = ROLES.get(role_name)
            if role_id:
                role = interaction.guild.get_role(role_id)
                if role and role in interaction.user.roles:
                    is_staff = True
                    break

        if not is_staff:
            await safe_send(interaction, "❌ Только сотрудники могут брать тикеты в работу.")
            return

        ticket_data = None
        for ticket in data.get("tickets", []):
            if ticket["ticket_id"] == self.ticket_id and ticket["status"] == "open":
                if ticket.get("assigned_to"):
                    await safe_send(interaction, f"❌ Тикет уже взят в работу сотрудником <@{ticket['assigned_to']}>.")
                    return
                ticket["assigned_to"] = interaction.user.id
                ticket_data = ticket
                break

        if not ticket_data:
            await safe_send(interaction, "❌ Тикет не найден.")
            return

        save_data(data)

        embed = discord.Embed(
            title="✅ ТИКЕТ ВЗЯТ В РАБОТУ",
            description=(
                f"Сотрудник {interaction.user.mention} взял тикет #{self.ticket_id} в работу.\n\n"
                f"**👤 От кого:** <@{ticket_data['user_id']}>\n"
                f"**📌 Тема:** {ticket_data['subject']}"
            ),
            color=0x00FF00,
            timestamp=datetime.now()
        )

        new_view = TicketManageView(self.ticket_id, self.user_id, self.channel_id)
        for item in new_view.children:
            if item.custom_id == "ticket_take":
                new_view.remove_item(item)
                break

        await interaction.message.edit(embed=embed, view=new_view)
        await safe_send(interaction, f"✅ Тикет #{self.ticket_id} взят в работу.")

    @discord.ui.button(label="✅ Закрыть тикет", style=discord.ButtonStyle.danger, custom_id="ticket_close", emoji="✅")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        is_staff = False
        for role_name in ["helper", "moderator", "admin"]:
            role_id = ROLES.get(role_name)
            if role_id:
                role = interaction.guild.get_role(role_id)
                if role and role in interaction.user.roles:
                    is_staff = True
                    break

        if not is_staff and interaction.user.id != self.user_id:
            await safe_send(interaction, "❌ Только автор тикета или сотрудник могут закрыть тикет.")
            return
        ticket_info = None
        assigned_staff = None
        for ticket in data.get("tickets", []):
            if ticket["ticket_id"] == self.ticket_id and ticket["status"] == "open":
                ticket_info = ticket
                assigned_staff = ticket.get("assigned_to")
                ticket["status"] = "closed"
                ticket["closed_by"] = interaction.user.id
                ticket["closed_at"] = datetime.now().isoformat()
                break

        if not ticket_info:
            await safe_send(interaction, "❌ Тикет не найден.")
            return

        if assigned_staff:
            update_staff_stats(assigned_staff, "tickets_solved")

        save_data(data)

        if is_staff and assigned_staff == interaction.user.id:
            embed = discord.Embed(
                title="⭐ ОЦЕНИТЕ РАБОТУ СОТРУДНИКА",
                description=(
                    f"Оцените работу сотрудника {interaction.user.mention} по решению вашего тикета #{self.ticket_id}.\n\n"
                    f"**👤 От кого:** <@{ticket_info['user_id']}>\n"
                    f"**📌 Тема:** {ticket_info['subject']}"
                ),
                color=0xFFD700,
                timestamp=datetime.now()
            )

            view = RatingView(self.ticket_id, self.user_id, assigned_staff)
            await interaction.message.edit(embed=embed, view=view)

            await safe_send(interaction, "🔒 Пожалуйста, оцените работу сотрудника.")
        else:
            embed = discord.Embed(
                title="🔒 ТИКЕТ ЗАКРЫТ",
                description=(
                    f"Тикет #{self.ticket_id} закрыт {interaction.user.mention}.\n\n"
                    f"**👤 От кого:** <@{ticket_info['user_id']}>\n"
                    f"**📌 Тема:** {ticket_info['subject']}"
                ),
                color=0x607D8B,
                timestamp=datetime.now()
            )
            await interaction.message.edit(embed=embed, view=None)

            await safe_send(interaction, f"✅ Тикет #{self.ticket_id} закрыт.")

            await asyncio.sleep(10)
            try:
                ch = interaction.guild.get_channel(self.channel_id)
                if ch:
                    await ch.delete()
            except:
                pass

class RatingView(discord.ui.View):
    def __init__(self, ticket_id, user_id, staff_id):
        super().__init__(timeout=300)
        self.ticket_id = ticket_id
        self.user_id = user_id
        self.staff_id = staff_id

    async def rate(self, interaction: discord.Interaction, rating: int):
        if interaction.user.id != self.user_id:
            await safe_send(interaction, "❌ Только автор тикета может оценивать работу.")
            return

        if "staff_ratings" not in data:
            data["staff_ratings"] = {}

        uid = str(self.staff_id)
        if uid not in data["staff_ratings"]:
            data["staff_ratings"][uid] = {"total_ratings": 0, "sum_ratings": 0, "ratings": []}

        data["staff_ratings"][uid]["total_ratings"] += 1
        data["staff_ratings"][uid]["sum_ratings"] += rating
        data["staff_ratings"][uid]["ratings"].append({
            "ticket_id": self.ticket_id,
            "rating": rating,
            "from_user": interaction.user.id,
            "timestamp": datetime.now().isoformat()
        })

        for ticket in data.get("tickets", []):
            if ticket["ticket_id"] == self.ticket_id:
                ticket["rating"] = rating
                break

        save_data(data)

        stars = "⭐" * rating + "☆" * (5 - rating)

        embed = discord.Embed(
            title="⭐ ТИКЕТ ЗАКРЫТ И ОЦЕНЁН",
            description=f"Тикет #{self.ticket_id} закрыт.\n\n**Оценка сотруднику:** {stars} ({rating}/5)",
            color=0x00FF00,
            timestamp=datetime.now()
        )
        await interaction.message.edit(embed=embed, view=None)

        await safe_send(interaction, "✅ Спасибо за вашу оценку!")

        await asyncio.sleep(10)
        try:
            ch = interaction.guild.get_channel(interaction.message.channel.id)
            if ch:
                await ch.delete()
        except:
            pass

    @discord.ui.button(label="⭐ 1", style=discord.ButtonStyle.danger, custom_id="rate_1", row=0)
    async def rate_1(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.rate(interaction, 1)

    @discord.ui.button(label="⭐ 2", style=discord.ButtonStyle.danger, custom_id="rate_2", row=0)
    async def rate_2(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.rate(interaction, 2)

    @discord.ui.button(label="⭐ 3", style=discord.ButtonStyle.primary, custom_id="rate_3", row=0)
    async def rate_3(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.rate(interaction, 3)

    @discord.ui.button(label="⭐ 4", style=discord.ButtonStyle.success, custom_id="rate_4", row=0)
    async def rate_4(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.rate(interaction, 4)

    @discord.ui.button(label="⭐ 5", style=discord.ButtonStyle.success, custom_id="rate_5", row=0)
    async def rate_5(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.rate(interaction, 5)

    @discord.ui.button(label="⏭ Пропустить", style=discord.ButtonStyle.secondary, custom_id="rate_skip", row=1)
    async def rate_skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await safe_send(interaction, "❌ Только автор тикета может пропустить оценку.")
            return

        embed = discord.Embed(
            title="🔒 ТИКЕТ ЗАКРЫТ",
            description=f"Тикет #{self.ticket_id} закрыт без оценки.",
            color=0x607D8B,
            timestamp=datetime.now()
        )
        await interaction.message.edit(embed=embed, view=None)

        await safe_send(interaction, f"✅ Тикет #{self.ticket_id} закрыт.")

        await asyncio.sleep(10)
        try:
            ch = interaction.guild.get_channel(interaction.message.channel.id)
            if ch:
                await ch.delete()
        except:
            pass

# ============================================================
# 🎛 УПРАВЛЕНИЕ ЗАЯВКАМИ
# ============================================================

class ApplicationManageView(discord.ui.View):
    def __init__(self, user_id, channel_id):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.channel_id = channel_id

    @discord.ui.button(label="✅ Принять", style=discord.ButtonStyle.green, custom_id="a_accept")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.moderate_members:
            await safe_send(interaction, "❌ Нет прав.")
            return

        member = interaction.guild.get_member(self.user_id)
        if member:
            for app in data.get("applications", []):
                if app["user_id"] == self.user_id and app["status"] == "pending":
                    app["status"] = "accepted"
            save_data(data)

            data["closed_applications"].append({
                "user_id": self.user_id,
                "user_name": member.name,
                "status": "Принята",
                "date": datetime.now().strftime("%d.%m.%Y %H:%M")
            })
            save_data(data)

        embed = interaction.message.embeds[0]
        embed.color = 0x00FF00
        embed.set_footer(text=f"✅ Принято: {interaction.user.name}")
        await interaction.message.edit(embed=embed, view=None)

        try:
            await member.send(embed=discord.Embed(
                title="✅ ЗАЯВКА ПРИНЯТА",
                description="Добро пожаловать в RevizeMC!",
                color=0x00FF00
            ))
        except:
            pass

        ch = interaction.guild.get_channel(self.channel_id)
        if ch:
            try:
                await ch.delete()
            except:
                pass

        await safe_send(interaction, f"✅ {member.name if member else 'Пользователь'} принят в RevizeMC.")
        await log_admin_action(interaction.guild, "ПРИНЯТИЕ ЗАЯВКИ", interaction.user.mention, f"User: <@{self.user_id}>")

    @discord.ui.button(label="⏳ Исп. срок", style=discord.ButtonStyle.primary, custom_id="a_probation")
    async def probation(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.moderate_members:
            await safe_send(interaction, "❌ Нет прав.")
            return

        member = interaction.guild.get_member(self.user_id)
        if member:
            end = datetime.now() + timedelta(days=PROBATION_DURATION_DAYS)
            for app in data.get("applications", []):
                if app["user_id"] == self.user_id and app["status"] == "pending":
                    app["status"] = "probation"
                    app["probation_until"] = end.isoformat()
            save_data(data)

            prob_embed = discord.Embed(
                title=f"⏳ НОВЫЙ УЧАСТНИК НА ИСПЫТАТЕЛЬНЫЙ СРОК ({PROBATION_DURATION_DAYS} ДН.)",
                description=(
                    f"**Участник:** {member.mention}\n"
                    f"**Окончание:** {end.strftime('%d.%m.%Y')}"
                ),
                color=0x9C27B0,
                timestamp=datetime.now()
            )
            prob_embed.add_field(name="Модератор", value=interaction.user.mention)
            await log_action(interaction.guild, CHANNELS["probation_log"], prob_embed)

            data["closed_applications"].append({
                "user_id": self.user_id,
                "user_name": member.name,
                "status": f"Исп. срок ({PROBATION_DURATION_DAYS} дн.)",
                "date": datetime.now().strftime("%d.%m.%Y %H:%M")
            })
            save_data(data)

        embed = interaction.message.embeds[0]
        embed.color = 0x9C27B0
        embed.set_footer(text=f"⏳ Исп. срок ({PROBATION_DURATION_DAYS} дн.): {interaction.user.name}")
        await interaction.message.edit(embed=embed, view=None)

        try:
            await member.send(embed=discord.Embed(
                title=f"⏳ ИСП. СРОК ({PROBATION_DURATION_DAYS} ДН.)",
                description=f"Окончание: {end.strftime('%d.%m.%Y')}",
                color=0x9C27B0
            ))
        except:
            pass

        ch = interaction.guild.get_channel(self.channel_id)
        if ch:
            try:
                await ch.delete()
            except:
                pass

        await safe_send(interaction, f"⏳ {member.name if member else 'Пользователь'} на исп. сроке.")
        await log_admin_action(interaction.guild, "ИСП. СРОК", interaction.user.mention, f"User: <@{self.user_id}> ({PROBATION_DURATION_DAYS} дн.)")

    @discord.ui.button(label="❌ Отказать", style=discord.ButtonStyle.red, custom_id="a_reject")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.moderate_members:
            await safe_send(interaction, "❌ Нет прав.")
            return
        modal = RejectModal(self.user_id, self.channel_id)
        await interaction.response.send_modal(modal)

class RejectModal(discord.ui.Modal, title="Причина отказа"):
    reason = discord.ui.TextInput(label="Причина", style=discord.TextStyle.paragraph, required=True, max_length=500)

    def __init__(self, user_id, channel_id):
        super().__init__()
        self.user_id = user_id
        self.channel_id = channel_id

    async def on_submit(self, interaction: discord.Interaction):
        member = interaction.guild.get_member(self.user_id)

        for app in data.get("applications", []):
            if app["user_id"] == self.user_id and app["status"] == "pending":
                app["status"] = "rejected"
                app["reject_reason"] = self.reason.value
        save_data(data)

        data["closed_applications"].append({
            "user_id": self.user_id,
            "user_name": member.name if member else f"ID:{self.user_id}",
            "status": f"Отклонена: {self.reason.value[:50]}",
            "date": datetime.now().strftime("%d.%m.%Y %H:%M")
        })
        save_data(data)

        if member:
            try:
                await member.send(embed=discord.Embed(
                    title="❌ ЗАЯВКА ОТКЛОНЕНА",
                    description=f"Причина: {self.reason.value}",
                    color=0xFF0000
                ))
            except:
                pass

        ch = interaction.guild.get_channel(self.channel_id)
        if ch:
            try:
                await ch.delete()
            except:
                pass

        await safe_send(interaction, f"❌ {member.name if member else 'Пользователь'} отклонён.")
        await log_admin_action(interaction.guild, "ОТКАЗ В ЗАЯВКЕ", interaction.user.mention, f"User: <@{self.user_id}>\nПричина: {self.reason.value}")

# ============================================================
# 🛠 КОМАНДЫ
# ============================================================

@bot.tree.command(name="setup_apply", description="Установить меню заявок", guild=discord.Object(id=GUILD_ID))
async def setup_apply(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await safe_send(interaction, "❌ Нет прав.")
        return

    embed = discord.Embed(
        title="⚙️ REVIZE MC • ЗАЯВКИ",
        description="Нажмите на кнопку, чтобы подать заявку на вступление в Мод.состав RevizeMC.",
        color=0xE0F7FA
    )
    if APPLY_IMAGE_URL:
        embed.set_image(url=APPLY_IMAGE_URL)

    await interaction.channel.send(embed=embed, view=ApplyMenuView())
    await safe_send(interaction, "✅ Меню заявок установлено.")

@bot.tree.command(name="setup_ticket", description="🎫 Установить меню тикетов", guild=discord.Object(id=GUILD_ID))
async def setup_ticket(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await safe_send(interaction, "❌ Нет прав.")
        return

    embed = discord.Embed(
        title="🎫 REVIZE MC • ТИКЕТЫ",
        description="Нажмите на кнопку, чтобы создать тикет для обращения к Мод.составу RevizeMC.",
        color=0x9C27B0
    )
    if TICKET_IMAGE_URL:
        embed.set_image(url=TICKET_IMAGE_URL)

    await interaction.channel.send(embed=embed, view=TicketMenuView())
    await safe_send(interaction, "✅ Меню тикетов установлено.")

@bot.tree.command(name="admin", description="🔒 Админ-панель", guild=discord.Object(id=GUILD_ID))
async def admin_panel(interaction: discord.Interaction):
    if interaction.user.id not in ADMIN_IDS:
        await safe_send(interaction, embed=discord.Embed(
            title="❌ ДОСТУП ЗАПРЕЩЁН",
            description="У вас нет доступа к админ-панели.",
            color=0xFF0000
        ))
        return
    modal = AdminPanelModal()
    await interaction.response.send_modal(modal)

@bot.tree.command(name="mystats", description="📊 Моя статистика", guild=discord.Object(id=GUILD_ID))
async def my_stats(interaction: discord.Interaction):
    is_staff = False
    for role_name in ["helper", "moderator", "admin"]:
        role_id = ROLES.get(role_name)
        if role_id:
            role = interaction.guild.get_role(role_id)
            if role and role in interaction.user.roles:
                is_staff = True
                break

    if not is_staff:
        await safe_send(interaction, "❌ Только сотрудники мод.состава могут просматривать свою статистику.")
        return

    rating = get_staff_rating(interaction.user.id)
    stats = get_staff_stats(interaction.user.id)

    if rating["total_ratings"] >= MIN_RATINGS_FOR_AVERAGE:
        stars = "⭐" * int(rating["display_rating"]) + "☆" * (5 - int(rating["display_rating"]))
        rating_text = f"{rating['display_rating']}⭐ ({stars}) — {rating['total_ratings']} оценок"
    else:
        rating_text = f"⏳ Недостаточно оценок ({rating['total_ratings']}/{MIN_RATINGS_FOR_AVERAGE})"

    embed = discord.Embed(
        title=f"📊 {interaction.user.display_name}",
        color=0x9C27B0,
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=interaction.user.display_avatar.url)
    embed.add_field(name="⭐ Рейтинг", value=rating_text, inline=False)
    embed.add_field(name="📋 Решено тикетов", value=str(stats["tickets_solved"]), inline=True)
    embed.add_field(name="🔴 Строгие выговоры", value=str(stats["strict_warnings"]), inline=True)
    embed.add_field(name="🟢 Устные выговоры", value=str(stats["verbal_warnings"]), inline=True)

    await safe_send(interaction, embed=embed)

@bot.tree.command(name="clear", description="🧹 Очистить чат", guild=discord.Object(id=GUILD_ID))
@app_commands.describe(amount="Количество сообщений для удаления (1-100)")
async def clear(interaction: discord.Interaction, amount: int):
    if not interaction.user.guild_permissions.manage_messages:
        await safe_send(interaction, "❌ Нет прав на управление сообщениями.", ephemeral=True)
        return

    if amount < 1 or amount > 100:
        await safe_send(interaction, "❌ Укажите число от 1 до 100.", ephemeral=True)
        return

    try:
        deleted = await interaction.channel.purge(limit=amount + 1)
        await safe_send(interaction, f"🧹 Удалено {len(deleted) - 1} сообщений.", ephemeral=True)
        await log_admin_action(interaction.guild, "ОЧИСТКА ЧАТА", interaction.user.mention,
                             f"Канал: {interaction.channel.mention}\nУдалено: {len(deleted) - 1} сообщений")
    except Exception as e:
        await safe_send(interaction, f"❌ Ошибка: {str(e)}", ephemeral=True)

@bot.tree.command(name="stats", description="📊 Статистика пользователя", guild=discord.Object(id=GUILD_ID))
@app_commands.describe(member="Чья")
async def stats(interaction: discord.Interaction, member: Optional[discord.Member] = None):
    target = member or interaction.user
    uid = str(target.id)
    apps = len([a for a in data.get("applications", []) if a["user_id"] == target.id])
    tickets = len([t for t in data.get("tickets", []) if t["user_id"] == target.id])

    embed = discord.Embed(title=f"📊 {target.display_name}", color=0xE0F7FA)
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(name="📋 Заявки", value=str(apps))
    embed.add_field(name="🎫 Тикеты", value=str(tickets))
    await safe_send(interaction, embed=embed)

@bot.tree.command(name="close", description="🔒 Закрыть канал заявки/тикета", guild=discord.Object(id=GUILD_ID))
async def close_request(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.moderate_members:
        await safe_send(interaction, "❌ Нет прав.")
        return

    if not (interaction.channel.name.startswith("📋-") or interaction.channel.name.startswith("🎫-")):
        await safe_send(interaction, "❌ Это не канал заявки или тикета.")
        return

    await safe_send(interaction, "🔒 Канал будет удалён через 5 секунд...")
    await asyncio.sleep(5)
    try:
        await interaction.channel.delete()
    except:
        pass

# ============================================================
# 🚀 ЗАПУСК
# ============================================================

if __name__ == "__main__":
    print("⚙️ Запуск RevizeMC Bot v3.12...")
    bot.run(TOKEN)