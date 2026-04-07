"""
Telegram Expense Tracking Bot
Tracks expenses via text and voice messages with AI-powered classification.
"""

import asyncio
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape as html_escape
from typing import List, Optional, Dict, Any
from pathlib import Path

import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.cm as mpl_cm

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from aiohttp import ClientSession, ClientError
from aiogram import Bot, Dispatcher, Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, FSInputFile
from dotenv import load_dotenv
from ollama import AsyncClient
from pydantic import ConfigDict
from pydantic_settings import BaseSettings
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Boolean, ForeignKey, select, func, desc
)
from sqlalchemy.ext.asyncio import (
    AsyncSession, async_sessionmaker, create_async_engine
)
from sqlalchemy.orm import declarative_base, relationship


# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# =============================================================================
# Configuration
# =============================================================================

class Settings(BaseSettings):
    """Application settings from environment variables."""
    TELEGRAM_BOT_TOKEN: str
    USER_IDS: str = ""
    DATABASE_URL: str = "sqlite:////app/data/expenses.db"
    OLLAMA_BASE_URL: str = "http://192.168.1.180:11434"
    OLLAMA_MODEL: str = "qwen3.5:9b"
    TRANSCRIPTION_SERVICE_URL: str = "http://192.168.1.180:8001/transcribe_text"
    LOG_LEVEL: str = "INFO"

    @property
    def allowed_user_ids(self) -> List[int]:
        """Parse comma-separated user IDs."""
        if not self.USER_IDS:
            return []
        return [int(uid.strip()) for uid in self.USER_IDS.split(",") if uid.strip()]

    model_config = ConfigDict(env_file=".env", extra="ignore")


settings = Settings()


# =============================================================================
# Database Models
# =============================================================================

Base = declarative_base()


class User(Base):
    """User model for storing Telegram user information."""
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False, index=True)
    username = Column(String(255))
    first_name = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)

    expenses = relationship("Expense", back_populates="user", cascade="all, delete-orphan")
    categories = relationship("Category", back_populates="user", cascade="all, delete-orphan")


class Expense(Base):
    """Expense model for storing expense records."""
    __tablename__ = 'expenses'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    category = Column(String(50), nullable=False, index=True)
    description = Column(String(500), nullable=False)
    raw_input = Column(String(1000))
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User", back_populates="expenses")


class Category(Base):
    """Category model for storing user expense categories."""
    __tablename__ = 'categories'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    name = Column(String(50), nullable=False)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="categories")


# =============================================================================
# Categories
# =============================================================================

CATEGORIES = [
    "Еда",
    "Транспорт",
    "Развлечения",
    "Аренда",
    "Комм.услуги",
    "Здоровье",
    "Образование",
    "Красота",
    "Одежда",
    "Другие"
]


# =============================================================================
# FSM States
# =============================================================================

class ExpenseStates(StatesGroup):
    """Finite State Machine states for expense processing."""
    waiting_transcription = State()
    confirming_transcription = State()
    correcting_expense = State()


class CategoryStates(StatesGroup):
    """Finite State Machine states for category management."""
    main_menu = State()
    adding_name = State()
    editing_select = State()
    editing_name = State()
    deleting_select = State()
    deleting_confirm = State()


class ChartStates(StatesGroup):
    """Finite State Machine states for chart generation."""
    selecting_period = State()
    selecting_type = State()


# =============================================================================
# Database Engine
# =============================================================================

# Convert sqlite:// to sqlite+aiosqlite:// for async support
db_url = settings.DATABASE_URL
if db_url.startswith("sqlite:///"):
    db_url = db_url.replace("sqlite:///", "sqlite+aiosqlite:///")
elif db_url.startswith("sqlite:////"):
    db_url = db_url.replace("sqlite:////", "sqlite+aiosqlite:////")

engine = create_async_engine(db_url, echo=False)
async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def init_database():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database initialized successfully")


async def get_or_create_user(session: AsyncSession, telegram_id: int,
                             username: Optional[str] = None,
                             first_name: Optional[str] = None) -> User:
    """Get existing user or create a new one."""
    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        logger.info(f"Created new user: {telegram_id}")

    # Ensure user has default categories (for both new and existing users)
    await category_manager.add_default_categories(session, user.id)

    return user


# =============================================================================
# Services
# =============================================================================

class TranscriptionService:
    """Service for transcribing voice messages via external API."""

    def __init__(self, service_url: str):
        self.service_url = service_url

    async def transcribe(self, file_path: str) -> Optional[str]:
        """
        Transcribe audio file via external service.

        Args:
            file_path: Path to the audio file

        Returns:
            Transcribed text or None if failed
        """
        try:
            async with ClientSession() as session:
                with open(file_path, 'rb') as audio_file:
                    data = {'file': audio_file}
                    async with session.post(self.service_url, data=data) as response:
                        if response.status == 200:
                            content_type = response.headers.get('Content-Type', '')
                            # Handle JSON response
                            if 'application/json' in content_type:
                                result = await response.json()
                                return result.get('text', '').strip()
                            # Handle plain text response
                            else:
                                text = await response.text()
                                return text.strip()
                        else:
                            error_text = await response.text()
                            logger.error(f"Transcription failed: {response.status} - {error_text}")
                            return None
        except ClientError as e:
            logger.error(f"Network error during transcription: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during transcription: {e}")
            return None


class AIProcessor:
    """Service for processing expense text with AI via Ollama."""

    def __init__(self, base_url: str, model: str):
        self.client = AsyncClient(host=base_url)
        self.model = model

    def _build_prompt(self, categories: List[str]) -> str:
        """Build the prompt template for expense extraction."""
        categories_str = '", "'.join(categories)
        return f"""Ты - ассистент для извлечения информации о расходах.
Извлеки информацию из описания и верни ТОЛЬКО валидный JSON.

Ввод: "{{user_input}}"

Категории: ["{categories_str}"]

Верни JSON с такой структурой:
{{
    "amount": <сумма числом, float>,
    "category": <одна из категорий>,
    "description": <краткое описание>
}}

Правила:
- Сумма: извлеки числовое значение
- Если категория не ясна - используй "Другие"
- Верни ТОЛЬКО JSON, без лишнего текста

Примеры:
Ввод: "Потратил 500 рублей на шаурму"
Вывод: {{"amount": 500, "category": "Еда", "description": "Шаурма"}}
Ввод: "2500 на проездной"
Вывод: {{"amount": 2500, "category": "Транспорт", "description": "Проездной"}}
"""

    async def extract_expense(
        self, user_input: str, categories: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Extract expense information from user input using AI.

        Args:
            user_input: Raw text input from user
            categories: List of available categories

        Returns:
            Dictionary with amount, category, description or None if failed
        """
        logger.debug(f"Processing expense with categories: {categories}")

        try:
            prompt = self._build_prompt(categories).replace("{user_input}", user_input)

            response = await self.client.chat(
                model=self.model,
                messages=[{'role': 'user', 'content': prompt}],
                options={'temperature': 0.1},
                think=False
            )

            response_text = response['message']['content'].strip()
            logger.debug(f"AI response: {response_text}")

            # Try to extract JSON from response
            if '```json' in response_text:
                json_start = response_text.find('```json') + 7
                json_end = response_text.find('```', json_start)
                response_text = response_text[json_start:json_end].strip()
            elif '```' in response_text:
                json_start = response_text.find('```') + 3
                json_end = response_text.find('```', json_start)
                response_text = response_text[json_start:json_end].strip()

            # Parse JSON
            result = json.loads(response_text)

            # Validate result
            if not all(key in result for key in ['amount', 'category', 'description']):
                logger.error(f"Invalid AI response structure: {result}")
                return None

            # Validate category
            if result['category'] not in categories:
                logger.warning(f"Unknown category '{result['category']}' not in {categories}")
                # Try to use "Другие" or first available category
                if 'Другие' in categories:
                    result['category'] = 'Другие'
                    logger.info(f"Using fallback category: Другие")
                elif categories:
                    result['category'] = categories[0]
                    logger.info(f"Using fallback category: {categories[0]}")
                else:
                    logger.error("No categories available for user")
                    return None

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            logger.error(f"Response text: {response_text}")
            return None
        except Exception as e:
            logger.error(f"Error during AI processing: {e}")
            return None


class ExpenseManager:
    """Service for managing expense operations."""

    async def add_expense(self, session: AsyncSession, user_id: int,
                          amount: float, category: str,
                          description: str, raw_input: str) -> Expense:
        """Add a new expense record."""
        expense = Expense(
            user_id=user_id,
            amount=amount,
            category=category,
            description=description,
            raw_input=raw_input
        )
        session.add(expense)
        await session.commit()
        await session.refresh(expense)
        return expense

    async def get_expenses_by_period(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Expense]:
        """Get expenses for a specific period."""
        query = select(Expense).where(
            Expense.user_id == user_id,
            Expense.created_at >= start_date
        )

        if end_date:
            query = query.where(Expense.created_at <= end_date)

        query = query.order_by(desc(Expense.created_at))

        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_expenses_by_category(
        self, session: AsyncSession, user_id: int,
        category: str, limit: int = 50
    ) -> List[Expense]:
        """Get expenses for a specific category."""
        query = select(Expense).where(
            Expense.user_id == user_id,
            Expense.category == category
        ).order_by(desc(Expense.created_at)).limit(limit)

        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_category_stats(
        self, session: AsyncSession, user_id: int,
        start_date: datetime, end_date: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Get expense statistics grouped by category."""
        query = select(
            Expense.category,
            func.sum(Expense.amount).label('total'),
            func.count(Expense.id).label('count')
        ).where(
            Expense.user_id == user_id,
            Expense.created_at >= start_date
        )

        if end_date:
            query = query.where(Expense.created_at <= end_date)

        query = query.group_by(Expense.category).order_by(desc('total'))

        result = await session.execute(query)
        stats = []
        for row in result.all():
            stats.append({
                'category': row[0],
                'total': float(row[1]),
                'count': row[2]
            })
        return stats


class CategoryManager:
    """Service for managing category operations."""

    async def get_user_categories(
        self, session: AsyncSession, user_id: int
    ) -> List[str]:
        """Get list of category names for user."""
        result = await session.execute(
            select(Category.name).where(Category.user_id == user_id)
        )
        return [row[0] for row in result.all()]

    async def add_default_categories(
        self, session: AsyncSession, user_id: int
    ) -> None:
        """Add default categories for a new user."""
        # Check if user already has categories
        existing = await self.get_user_categories(session, user_id)
        if existing:
            return

        default_cats = [
            "Еда", "Транспорт", "Развлечения", "Аренда", "Комм.услуги",
            "Здоровье", "Образование", "Красота", "Одежда", "Другие"
        ]
        for cat_name in default_cats:
            category = Category(
                user_id=user_id,
                name=cat_name,
                is_default=True
            )
            session.add(category)
        await session.commit()
        logger.info(f"Added default categories for user {user_id}")

    async def create_category(
        self, session: AsyncSession, user_id: int, name: str
    ) -> Category:
        """Create a new category."""
        category = Category(user_id=user_id, name=name)
        session.add(category)
        await session.commit()
        await session.refresh(category)
        return category

    async def update_category(
        self, session: AsyncSession, category_id: int,
        user_id: int, new_name: str
    ) -> Optional[Category]:
        """Update category name."""
        result = await session.execute(
            select(Category).where(
                Category.id == category_id,
                Category.user_id == user_id
            )
        )
        category = result.scalar_one_or_none()
        if category:
            category.name = new_name
            await session.commit()
            await session.refresh(category)
        return category

    async def delete_category(
        self, session: AsyncSession, category_id: int, user_id: int
    ) -> bool:
        """Delete a category."""
        result = await session.execute(
            select(Category).where(
                Category.id == category_id,
                Category.user_id == user_id
            )
        )
        category = result.scalar_one_or_none()
        if category:
            await session.delete(category)
            await session.commit()
            return True
        return False

    async def get_category_by_name(
        self, session: AsyncSession, user_id: int, name: str
    ) -> Optional[Category]:
        """Find category by name."""
        result = await session.execute(
            select(Category).where(
                Category.user_id == user_id,
                Category.name == name
            )
        )
        return result.scalar_one_or_none()

    async def get_all_categories(
        self, session: AsyncSession, user_id: int
    ) -> List[Category]:
        """Get all category objects for user."""
        result = await session.execute(
            select(Category).where(
                Category.user_id == user_id
            ).order_by(Category.name)
        )
        return list(result.scalars().all())


class ChartService:
    """Service for generating expense charts."""

    def __init__(self):
        # Set matplotlib to support Cyrillic
        plt.rcParams['font.sans-serif'] = ['DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

    async def generate_stacked_bar_chart(
        self,
        expenses: List[Expense],
        period: str,
        user_categories: List[str]
    ) -> Optional[str]:
        """
        Generate a stacked bar chart.

        Args:
            expenses: List of expense records
            period: 'week' or 'month'
            user_categories: List of user's category names

        Returns:
            Path to generated chart image or None if failed
        """
        if not expenses:
            return None

        # Prepare data
        if period == 'week':
            # Group by day and category
            dates = sorted(set(e.created_at.date() for e in expenses))
            date_labels = [d.strftime('%d.%m') for d in dates]

            # Build matrix: rows=dates, cols=categories
            data = {cat: [0] * len(dates) for cat in user_categories}
            for i, date in enumerate(dates):
                for e in expenses:
                    if e.created_at.date() == date and e.category in user_categories:
                        data[e.category][i] += e.amount

            x_label = "Даты"
            title = "Расходы за неделю"

        else:  # month
            # Group by week and category
            weeks = sorted(set((e.created_at.day - 1) // 7 for e in expenses))
            week_labels = [f"Неделя {w + 1}" for w in weeks]

            # Build matrix
            data = {cat: [0] * len(weeks) for cat in user_categories}
            for i, week_num in enumerate(weeks):
                for e in expenses:
                    if (e.created_at.day - 1) // 7 == week_num and e.category in user_categories:
                        data[e.category][i] += e.amount

            x_label = "Недели"
            title = "Расходы за месяц"

        # Filter out categories with zero data
        data = {k: v for k, v in data.items() if sum(v) > 0}

        if not data:
            return None

        # Sort by total amount
        sorted_cats = sorted(data.keys(), key=lambda k: sum(data[k]), reverse=True)
        x_pos = range(len(date_labels if period == 'week' else week_labels))

        # Create stacked bar chart
        fig, ax = plt.subplots(figsize=(12, 6))

        # Get colors
        colors = mpl_cm.tab20(range(len(sorted_cats)))

        # Plot stacked bars
        bottom = [0] * len(x_pos)
        for i, cat in enumerate(sorted_cats):
            values = data[cat]
            ax.bar(x_pos, values, bottom=bottom, label=cat, color=colors[i], width=0.6)
            bottom = [b + v for b, v in zip(bottom, values)]

        # Customize chart
        ax.set_xlabel(x_label, fontsize=11)
        ax.set_ylabel('Сумма (₽)', fontsize=11)
        ax.set_title(title, fontsize=14, fontweight='bold')
        ax.set_xticks(x_pos)
        ax.set_xticklabels(date_labels if period == 'week' else week_labels, rotation=45, ha='right')
        ax.legend(loc='upper left', bbox_to_anchor=(1, 1), fontsize=9)
        ax.grid(axis='y', alpha=0.3, linestyle='--')

        # Format y-axis as currency
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'{int(x):,}'))

        plt.tight_layout()

        # Save to file
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/chart_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()

        return file_path

    async def generate_pie_chart(
        self,
        expenses: List[Expense],
        user_categories: List[str]
    ) -> Optional[str]:
        """
        Generate a pie chart for category distribution.

        Args:
            expenses: List of expense records
            user_categories: List of user's category names

        Returns:
            Path to generated chart image or None if failed
        """
        if not expenses:
            return None

        # Calculate totals by category
        category_totals = defaultdict(float)
        for e in expenses:
            if e.category in user_categories:
                category_totals[e.category] += e.amount

        if not category_totals:
            return None

        # Sort by amount
        sorted_data = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

        # Create pie chart
        fig, ax = plt.subplots(figsize=(10, 8))

        labels = [cat for cat, _ in sorted_data]
        sizes = [amount for _, amount in sorted_data]
        colors = mpl_cm.tab20(range(len(labels)))

        wedges, texts, autotexts = ax.pie(
            sizes,
            labels=labels,
            colors=colors,
            autopct='%1.1f%%',
            startangle=90,
            textprops={'fontsize': 10}
        )

        # Make percentage text bold
        for autotext in autotexts:
            autotext.set_fontsize(10)
            autotext.set_fontweight('bold')

        ax.set_title('Распределение расходов по категориям', fontsize=14, fontweight='bold')

        # Add legend with amounts
        legend_labels = [f'{cat}: {int(amount):,} ₽' for cat, amount in sorted_data]
        ax.legend(legend_labels, loc='upper left', bbox_to_anchor=(1, 1), fontsize=9)

        plt.tight_layout()

        # Save to file
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/pie_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()

        return file_path

    async def generate_line_chart(
        self,
        expenses: List[Expense]
    ) -> Optional[str]:
        """
        Generate a line chart showing expense trend.

        Args:
            expenses: List of expense records

        Returns:
            Path to generated chart image or None if failed
        """
        if not expenses:
            return None

        # Group by date and calculate daily totals
        daily_totals = defaultdict(float)
        for e in expenses:
            date = e.created_at.date()
            daily_totals[date] += e.amount

        if not daily_totals:
            return None

        # Sort by date
        sorted_dates = sorted(daily_totals.keys())
        amounts = [daily_totals[d] for d in sorted_dates]

        # Create line chart
        fig, ax = plt.subplots(figsize=(12, 6))

        ax.plot(
            range(len(sorted_dates)),
            amounts,
            marker='o',
            linewidth=2,
            markersize=6,
            color='#2E86AB'
        )

        # Fill area under line
        ax.fill_between(range(len(sorted_dates)), amounts, alpha=0.3, color='#2E86AB')

        # Customize
        date_labels = [d.strftime('%d.%m') for d in sorted_dates]
        ax.set_xticks(range(len(sorted_dates)))
        ax.set_xticklabels(date_labels, rotation=45, ha='right')
        ax.set_xlabel('Дата', fontsize=11)
        ax.set_ylabel('Сумма (₽)', fontsize=11)
        ax.set_title('Динамика расходов', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3, linestyle='--')

        # Format y-axis
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'{int(x):,}'))

        # Add value labels on points
        for i, (date, amount) in enumerate(zip(sorted_dates, amounts)):
            ax.annotate(
                f'{int(amount)}',
                (i, amount),
                textcoords="offset points",
                xytext=(0, 10),
                ha='center',
                fontsize=8
            )

        plt.tight_layout()

        # Save to file
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/line_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()

        return file_path


class ExportService:
    """Service for exporting expenses to PDF."""

    def __init__(self):
        # Register Cyrillic font
        try:
            # Try common Linux fonts with Cyrillic support
            font_paths = [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
                '/usr/share/fonts/truetype/freefont/FreeSans.ttf',
                '/usr/share/fonts/TTF/DejaVuSans.ttf',
                '/app/fonts/DejaVuSans.ttf',  # Fallback in app directory
            ]

            font_registered = False
            for font_path in font_paths:
                if os.path.exists(font_path):
                    pdfmetrics.registerFont(TTFont('Cyrillic', font_path))
                    font_registered = True
                    logger.info(f"Registered Cyrillic font from: {font_path}")
                    break

            if not font_registered:
                logger.warning("No Cyrillic font found, PDF may not display Russian text correctly")
        except Exception as e:
            logger.error(f"Error registering Cyrillic font: {e}")

    async def generate_pdf_report(
        self,
        expenses: List[Expense],
        username: Optional[str] = None
    ) -> Optional[str]:
        """
        Generate a PDF report of all expenses.

        Args:
            expenses: List of expense records
            username: User's username for the report title

        Returns:
            Path to generated PDF file or None if failed
        """
        if not expenses:
            return None

        try:
            # Create temp directory
            os.makedirs("/tmp/exports", exist_ok=True)
            file_path = f"/tmp/exports/expenses_{datetime.now().timestamp()}.pdf"

            # Create PDF
            doc = SimpleDocTemplate(
                file_path,
                pagesize=landscape(A4),
                rightMargin=1*cm,
                leftMargin=1*cm,
                topMargin=1*cm,
                bottomMargin=1*cm
            )

            # Container for PDF elements
            elements = []

            # Get font name (Cyrillic if registered, else default)
            font_name = 'Cyrillic' if 'Cyrillic' in pdfmetrics.getRegisteredFontNames() else 'Helvetica'

            # Title
            user_label = f"@{username}" if username else "Пользователь"
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=getSampleStyleSheet()['Heading1'],
                fontName=font_name,
                fontSize=18,
                textColor=colors.HexColor('#2E86AB'),
                alignment=1  # center
            )
            elements.append(Paragraph(f"📊 Отчет о расходах: {user_label}", title_style))
            elements.append(Spacer(1, 0.5*cm))

            # Summary
            total = sum(e.amount for e in expenses)
            summary_style = ParagraphStyle(
                'Summary',
                fontName=font_name,
                fontSize=11,
                alignment=1
            )
            elements.append(Paragraph(
                f"<b>Всего записей:</b> {len(expenses)} | "
                f"<b>Общая сумма:</b> {total:.2f} ₽ | "
                f"<b>Период:</b> {expenses[0].created_at.strftime('%d.%m.%Y')} - {expenses[-1].created_at.strftime('%d.%m.%Y')}",
                summary_style
            ))
            elements.append(Spacer(1, 0.5*cm))

            # Table data
            table_data = [['Дата', 'Категория', 'Сумма (₽)', 'Описание']]

            for e in expenses:
                date_str = e.created_at.strftime('%d.%m.%Y %H:%M')
                table_data.append([
                    date_str,
                    html_escape(e.category),
                    f"{e.amount:.2f}",
                    html_escape(e.description or '-')
                ])

            # Create table
            table = Table(table_data, repeatRows=1)

            # Table style
            table_style = TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2E86AB')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (2, 0), (2, -1), 'RIGHT'),  # Amount column right-aligned
                ('FONTNAME', (0, 0), (-1, -1), font_name),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
            ])
            table.setStyle(table_style)

            # Alternative row colors
            for i in range(1, len(table_data)):
                if i % 2 == 0:
                    table.setStyle(TableStyle([
                        ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F0F0F0'))
                    ]))

            elements.append(table)

            # Build PDF
            doc.build(elements)

            return file_path

        except Exception as e:
            logger.error(f"Error generating PDF: {e}")
            return None


# =============================================================================
# Initialize Services
# =============================================================================

transcription_service = TranscriptionService(settings.TRANSCRIPTION_SERVICE_URL)
ai_processor = AIProcessor(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
expense_manager = ExpenseManager()
category_manager = CategoryManager()
chart_service = ChartService()
export_service = ExportService()


# =============================================================================
# Initialize Services
# =============================================================================

transcription_service = TranscriptionService(settings.TRANSCRIPTION_SERVICE_URL)
ai_processor = AIProcessor(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL)
expense_manager = ExpenseManager()
category_manager = CategoryManager()


# =============================================================================
# Bot Setup
# =============================================================================

bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()
router = Router()


# =============================================================================
# Middleware
# =============================================================================

async def auth_middleware(handler, event, data):
    """Middleware to check if user is authorized."""
    # Get user ID from different event types
    user_id = None

    if isinstance(event, Message):
        user_id = event.from_user.id
    elif hasattr(event, 'callback_query'):
        if event.callback_query and event.callback_query.from_user:
            user_id = event.callback_query.from_user.id
    elif hasattr(event, 'from_user'):
        user_id = event.from_user.id

    # Check authorization
    if user_id and settings.allowed_user_ids and user_id not in settings.allowed_user_ids:
        logger.warning(f"Unauthorized access attempt from user_id: {user_id}")
        return  # Ignore unauthorized users

    return await handler(event, data)


# =============================================================================
# Keyboards
# =============================================================================

def get_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for transcription confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Верно", callback_data="confirm_transcription_true"),
            InlineKeyboardButton(text="✗ Изменить", callback_data="confirm_transcription_false")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_expense_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for expense confirmation."""
    buttons = [
        [
            InlineKeyboardButton(text="✓ Сохранить", callback_data="save_expense_true"),
            InlineKeyboardButton(text="✗ Изменить", callback_data="save_expense_false")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_category_keyboard(categories: Optional[List[str]] = None) -> InlineKeyboardMarkup:
    """Create inline keyboard with all categories."""
    if categories is None:
        categories = CATEGORIES

    buttons = []
    row = []
    for i, category in enumerate(categories):
        row.append(InlineKeyboardButton(
            text=category,
            callback_data=f"category_{category}"
        ))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_category_management_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for category management main menu."""
    buttons = [
        [
            InlineKeyboardButton(text="➕ Добавить", callback_data="categories_add"),
            InlineKeyboardButton(text="✏️ Редактировать", callback_data="categories_edit")
        ],
        [
            InlineKeyboardButton(text="🗑️ Удалить", callback_data="categories_delete"),
            InlineKeyboardButton(text="❌ Закрыть", callback_data="categories_cancel")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_categories_list_keyboard(
    categories: List[Category], prefix: str
) -> InlineKeyboardMarkup:
    """Create inline keyboard with list of categories."""
    buttons = []
    row = []
    for i, category in enumerate(categories):
        row.append(InlineKeyboardButton(
            text=category.name,
            callback_data=f"{prefix}_{category.id}"
        ))
        if len(row) == 2 or i == len(categories) - 1:
            buttons.append(row)
            row = []
    # Add cancel button
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="categories_main")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_confirm_delete_keyboard(category_id: int) -> InlineKeyboardMarkup:
    """Create inline keyboard for delete confirmation."""
    buttons = [
        [
            InlineKeyboardButton(
                text="✅ Да, удалить",
                callback_data=f"confirm_delete_{category_id}"
            ),
            InlineKeyboardButton(text="❌ Отмена", callback_data="categories_main")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_chart_period_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for chart period selection."""
    buttons = [
        [
            InlineKeyboardButton(text="📅 Неделя", callback_data="chart_period_week"),
            InlineKeyboardButton(text="📆 Месяц", callback_data="chart_period_month")
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="chart_cancel")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_chart_type_keyboard() -> InlineKeyboardMarkup:
    """Create inline keyboard for chart type selection."""
    buttons = [
        [
            InlineKeyboardButton(text="📊 Гистограмма", callback_data="chart_type_bar"),
            InlineKeyboardButton(text="📈 Линия", callback_data="chart_type_line")
        ],
        [InlineKeyboardButton(text="🥧 Круговая", callback_data="chart_type_pie")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="chart_back_period")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# =============================================================================
# Command Handlers
# =============================================================================

@router.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    """Handle /start command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    welcome_text = (
        "👋 Привет! Я бот для учета расходов.\n\n"
        "📝 <b>Как пользоваться:</b>\n"
        "• Просто отправь сумму и описание (например: \"500 рублей на кофе\")\n"
        "• Или отправь голосовое сообщение\n\n"
        "📊 <b>Команды:</b>\n"
        "/today - Расходы за сегодня\n"
        "/week - Расходы за неделю\n"
        "/month - Расходы за месяц\n"
        "/category &lt;категория&gt; - Расходы по категории\n"
        "/stats - Статистика по категориям\n"
        "/chart - Графики расходов\n"
        "/export - Экспорт в PDF\n"
        "/categories - Управление категориями\n\n"
        f"🏷️ <b>Категории:</b> {', '.join(categories) if categories else 'Не заданы'}"
    )
    await message.answer(welcome_text, parse_mode="HTML")


@router.message(Command("help"))
async def cmd_help(message: types.Message) -> None:
    """Handle /help command."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    help_text = (
        "📖 <b>Справка по боту</b>\n\n"
        "<b>Добавление расхода:</b>\n"
        "• Текст: \"500 на обед\" или \"Потратил 1500 рублей на такси\"\n"
        "• Голосовое: просто скажи сумму и описание\n\n"
        "<b>Просмотр расходов:</b>\n"
        "/today - Сегодня\n"
        "/week - За эту неделю\n"
        "/month - За этот месяц\n"
        "/category Еда - По конкретной категории\n\n"
        "<b>Статистика и графики:</b>\n"
        "/stats - Сводка по категориям\n"
        "/chart - Графики (гистограмма, линия, круговая)\n\n"
        "<b>Экспорт:</b>\n"
        "/export - Скачать все расходы в PDF\n\n"
        "<b>Управление:</b>\n"
        "/categories - Добавить/удалить/редактировать категории\n\n"
        f"<b>Доступные категории:</b>\n{', '.join(categories) if categories else 'Не заданы'}"
    )
    await message.answer(help_text, parse_mode="HTML")


@router.message(Command("today"))
async def cmd_today(message: types.Message) -> None:
    """Handle /today command - show expenses for today grouped by category."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)

        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        expenses = await expense_manager.get_expenses_by_period(
            session, user.id, today_start
        )

        if not expenses:
            await message.answer("📭 За сегодня расходов нет.")
            return

        # Group by category
        by_category: Dict[str, List[Expense]] = {}
        for e in expenses:
            if e.category not in by_category:
                by_category[e.category] = []
            by_category[e.category].append(e)

        # Sort categories by total amount
        category_totals = {
            cat: sum(e.amount for e in exps)
            for cat, exps in by_category.items()
        }
        sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

        total = sum(e.amount for e in expenses)
        today_str = datetime.utcnow().strftime('%d.%m.%Y')
        response = (
            f"📅 <b>Расходы за сегодня</b> ({today_str})\n"
            f"💰 Всего: {total:.0f} ₽\n\n"
        )

        for category, cat_total in sorted_categories:
            category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
            response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} ₽</b>\n"
            for e in category_expenses:
                time_str = e.created_at.strftime('%H:%M')
                desc = f" — {html_escape(e.description)}" if e.description else ""
                response += f"• {time_str} — {e.amount:.0f} ₽{desc}\n"
            response += "\n"

        await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("week"))
async def cmd_week(message: types.Message) -> None:
    """Handle /week command - show expenses for current week grouped by category."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)

        week_start = datetime.utcnow() - timedelta(days=datetime.utcnow().weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)

        expenses = await expense_manager.get_expenses_by_period(
            session, user.id, week_start
        )

        if not expenses:
            await message.answer("📭 За эту неделю расходов нет.")
            return

        # Group by category
        by_category: Dict[str, List[Expense]] = {}
        for e in expenses:
            if e.category not in by_category:
                by_category[e.category] = []
            by_category[e.category].append(e)

        # Sort categories by total amount
        category_totals = {
            cat: sum(e.amount for e in exps)
            for cat, exps in by_category.items()
        }
        sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

        total = sum(e.amount for e in expenses)
        week_end = week_start + timedelta(days=6)
        response = (
            f"📅 <b>Расходы за неделю</b>\n"
            f"📆 {week_start.strftime('%d.%m')} - {week_end.strftime('%d.%m')}\n"
            f"💰 Всего: {total:.0f} ₽\n\n"
        )

        for category, cat_total in sorted_categories:
            category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
            response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} ₽</b>\n"
            for e in category_expenses:
                date_str = e.created_at.strftime('%d.%m')
                desc = f" — {html_escape(e.description)}" if e.description else ""
                response += f"• {date_str} — {e.amount:.0f} ₽{desc}\n"
            response += "\n"

        await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("month"))
async def cmd_month(message: types.Message) -> None:
    """Handle /month command - show expenses for current month grouped by weeks."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)

        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        expenses = await expense_manager.get_expenses_by_period(
            session, user.id, month_start
        )

        if not expenses:
            await message.answer("📭 За этот месяц расходов нет.")
            return

        # Group by week
        from collections import defaultdict
        weeks: Dict[int, List[Expense]] = defaultdict(list)
        for e in expenses:
            week_num = (e.created_at.day - 1) // 7 + 1
            weeks[week_num].append(e)

        total = sum(e.amount for e in expenses)
        month_name = month_start.strftime('%B %Y')
        response = f"📅 <b>Расходы за месяц ({month_name})</b>\n💰 Всего: {total:.0f} ₽\n\n"

        for week_num in sorted(weeks.keys()):
            week_expenses = weeks[week_num]
            week_total = sum(e.amount for e in week_expenses)

            # Find date range for this week
            week_start = (week_num - 1) * 7 + 1
            week_end = min(week_num * 7, (month_start.replace(month=month_start.month % 12 + 1, day=1) - timedelta(days=1)).day)

            response += f"📊 <b>Неделя {week_num}</b> ({week_start:02d}.{month_start.strftime('%m')} - {week_end:02d}.{month_start.strftime('%m')})\n💰 Всего: {week_total:.0f} ₽\n\n"

            # Group by category within the week
            by_category: Dict[str, List[Expense]] = defaultdict(list)
            for e in week_expenses:
                by_category[e.category].append(e)

            # Sort categories by total amount
            category_totals = {
                cat: sum(ex.amount for ex in exps)
                for cat, exps in by_category.items()
            }
            sorted_categories = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

            for category, cat_total in sorted_categories:
                category_expenses = sorted(by_category[category], key=lambda x: x.created_at, reverse=True)
                response += f"🏷️ <b>{html_escape(category)}: {cat_total:.0f} ₽</b>\n"
                for e in category_expenses:
                    date_str = e.created_at.strftime('%d.%m')
                    desc = f" — {html_escape(e.description)}" if e.description else ""
                    response += f"• {date_str} — {e.amount:.0f} ₽{desc}\n"
                response += "\n"

        await message.answer(response.strip(), parse_mode="HTML")


@router.message(Command("category"))
async def cmd_category(message: types.Message) -> None:
    """Handle /category command - show expenses for specific category."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_user_categories(session, user.id)

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "📝 Укажите категорию. Например: /category Еда\n\n"
            f"Доступные: {', '.join(categories) if categories else 'Сначала создайте категории через /categories'}"
        )
        return

    category_name = args[1].strip()
    if category_name not in categories:
        await message.answer(
            f"❌ Категория '{html_escape(category_name)}' не найдена.\n\n"
            f"Доступные: {', '.join(categories) if categories else 'Сначала создайте категории через /categories'}"
        )
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)

        expenses = await expense_manager.get_expenses_by_category(
            session, user.id, category_name
        )

        if not expenses:
            await message.answer(f"📭 Расходов в категории '{html_escape(category_name)}' нет.")
            return

        total = sum(e.amount for e in expenses)
        response = f"📊 <b>Расходы: {html_escape(category_name)}</b>\n💰 Всего: {total:.2f} ₽\n📝 Записей: {len(expenses)}\n\n"

        for expense in expenses[:20]:
            date_str = expense.created_at.strftime("%d.%m")
            response += f"• {date_str} - {expense.amount:.0f} ₽\n"
            if expense.description:
                response += f"  └ {html_escape(expense.description)}\n"

        await message.answer(response, parse_mode="HTML")


@router.message(Command("stats"))
async def cmd_stats(message: types.Message) -> None:
    """Handle /stats command - show expense statistics by category."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)

        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        stats = await expense_manager.get_category_stats(
            session, user.id, month_start
        )

        if not stats:
            await message.answer("📭 За этот месяц расходов нет.")
            return

        total = sum(s['total'] for s in stats)
        response = f"📊 <b>Статистика за месяц</b>\n💰 Всего: {total:.2f} ₽\n\n"

        for stat in stats:
            percentage = (stat['total'] / total * 100) if total > 0 else 0
            response += f"• {stat['category']}: {stat['total']:.0f} ₽ ({percentage:.1f}%)\n"

        await message.answer(response, parse_mode="HTML")


@router.message(Command("categories"))
async def cmd_categories(message: types.Message, state: FSMContext) -> None:
    """Handle /categories command - show category management menu."""
    async with async_session_maker() as session:
        user = await get_or_create_user(session, message.from_user.id)
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await message.answer("❌ У вас пока нет категорий.")
        return

    category_names = [c.name for c in categories]
    response = (
        f"📊 <b>Управление категориями</b>\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_add", CategoryStates.main_menu)
async def categories_add(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle add category button."""
    await callback.message.edit_text(
        "✏️ <b>Новая категория</b>\n\n"
        "Введите название новой категории:",
        parse_mode="HTML"
    )
    await state.set_state(CategoryStates.adding_name)
    await callback.answer()


@router.message(CategoryStates.adding_name)
async def categories_add_name(message: types.Message, state: FSMContext) -> None:
    """Handle new category name input."""
    name = message.text.strip()

    if len(name) < 2 or len(name) > 50:
        await message.answer(
            "❌ Название должно быть от 2 до 50 символов.\n"
            "Попробуйте еще раз:"
        )
        return

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )

        # Check if category already exists
        existing = await category_manager.get_category_by_name(session, user.id, name)
        if existing:
            await message.answer(f"❌ Категория '{html_escape(name)}' уже существует.\nВведите другое название:")
            return

        await category_manager.create_category(session, user.id, name)
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория '<b>{html_escape(name)}</b>' добавлена!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_edit", CategoryStates.main_menu)
async def categories_edit(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle edit category button - show list."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await callback.message.edit_text("❌ У вас пока нет категорий.")
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "✏️ <b>Выберите категорию для редактирования:</b>",
        parse_mode="HTML",
        reply_markup=get_categories_list_keyboard(categories, "edit_category")
    )
    await state.set_state(CategoryStates.editing_select)
    await callback.answer()


@router.callback_query(F.data.startswith("edit_category_"), CategoryStates.editing_select)
async def edit_category_select(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection for editing."""
    category_id = int(callback.data.replace("edit_category_", ""))

    await state.update_data(editing_category_id=category_id)
    await callback.message.edit_text(
        "✏️ <b>Введите новое название категории:</b>",
        parse_mode="HTML"
    )
    await state.set_state(CategoryStates.editing_name)
    await callback.answer()


@router.message(CategoryStates.editing_name)
async def edit_category_name(message: types.Message, state: FSMContext) -> None:
    """Handle new category name input for editing."""
    new_name = message.text.strip()

    if len(new_name) < 2 or len(new_name) > 50:
        await message.answer(
            "❌ Название должно быть от 2 до 50 символов.\n"
            "Попробуйте еще раз:"
        )
        return

    data = await state.get_data()
    category_id = data.get('editing_category_id')

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )

        # Check if category already exists
        existing = await category_manager.get_category_by_name(session, user.id, new_name)
        if existing and existing.id != category_id:
            await message.answer(f"❌ Категория '{html_escape(new_name)}' уже существует.\nВведите другое название:")
            return

        updated = await category_manager.update_category(session, category_id, user.id, new_name)
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория переименована в '<b>{html_escape(new_name)}</b>'!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names)}\n\n"
        f"Выберите действие:"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_category_management_keyboard())
    await state.set_state(CategoryStates.main_menu)


@router.callback_query(F.data == "categories_delete", CategoryStates.main_menu)
async def categories_delete(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle delete category button - show list."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    if not categories:
        await callback.message.edit_text("❌ У вас пока нет категорий.")
        await state.clear()
        await callback.answer()
        return

    await callback.message.edit_text(
        "🗑️ <b>Выберите категорию для удаления:</b>",
        parse_mode="HTML",
        reply_markup=get_categories_list_keyboard(categories, "delete_category")
    )
    await state.set_state(CategoryStates.deleting_select)
    await callback.answer()


@router.callback_query(F.data.startswith("delete_category_"), CategoryStates.deleting_select)
async def delete_category_select(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection for deletion - show confirmation."""
    category_id = int(callback.data.replace("delete_category_", ""))

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        category = await session.get(Category, category_id)

        # Get expense stats for this category
        result = await session.execute(
            select(Expense).where(
                Expense.user_id == user.id,
                Expense.category == category.name
            )
        )
        expenses = list(result.scalars().all())
        total_amount = sum(e.amount for e in expenses)
        count = len(expenses)

    if not category:
        await callback.message.edit_text("❌ Категория не найдена.")
        await state.clear()
        await callback.answer()
        return

    await state.update_data(deleting_category_id=category_id)

    stats_text = f"\n📊 <b>Статистика по категории:</b>\n💰 Всего потрачено: {total_amount:.0f} ₽\n📝 Количество записей: {count}" if count > 0 else ""

    await callback.message.edit_text(
        f"⚠️ <b>Удалить категорию '{html_escape(category.name)}'?</b>\n\n"
        f"{stats_text}\n\n"
        "Все расходы с этой категорией останутся в истории, но сама категория будет удалена.",
        parse_mode="HTML",
        reply_markup=get_confirm_delete_keyboard(category_id)
    )
    await state.set_state(CategoryStates.deleting_confirm)
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_"), CategoryStates.deleting_confirm)
async def confirm_delete(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmed category deletion."""
    category_id = int(callback.data.replace("confirm_delete_", ""))

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )

        deleted = await category_manager.delete_category(session, category_id, user.id)
        categories = await category_manager.get_all_categories(session, user.id)

    if not deleted:
        await callback.message.edit_text("❌ Не удалось удалить категорию.")
        await state.clear()
        await callback.answer()
        return

    category_names = [c.name for c in categories]
    response = (
        f"✅ Категория удалена!\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names) if category_names else 'Пусто'}\n\n"
        f"Выберите действие:"
    )
    await callback.message.edit_text(
        response,
        parse_mode="HTML",
        reply_markup=get_category_management_keyboard() if category_names else None
    )
    await state.set_state(CategoryStates.main_menu)
    await callback.answer()


@router.callback_query(F.data == "categories_cancel", CategoryStates.main_menu)
async def categories_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle cancel button - close the menu."""
    await callback.message.edit_text(
        "❌ Меню закрыто. Нажмите /categories чтобы открыть снова.",
        reply_markup=None
    )
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "categories_main", CategoryStates)
async def categories_main(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle return to main menu."""
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_all_categories(session, user.id)

    category_names = [c.name for c in categories]
    response = (
        f"📊 <b>Управление категориями</b>\n\n"
        f"🏷️ <b>Ваши категории:</b>\n{', '.join(category_names) if category_names else 'Пусто'}\n\n"
        f"Выберите действие:"
    )
    await callback.message.edit_text(
        response,
        parse_mode="HTML",
        reply_markup=get_category_management_keyboard()
    )
    await state.set_state(CategoryStates.main_menu)
    await callback.answer()


# =============================================================================
# Chart Command and Handlers
# =============================================================================

@router.message(Command("chart"))
async def cmd_chart(message: types.Message, state: FSMContext) -> None:
    """Handle /chart command - show chart generation menu."""
    await message.answer(
        "📊 <b>Генерация графиков</b>\n\n"
        "Выберите период для анализа:",
        parse_mode="HTML",
        reply_markup=get_chart_period_keyboard()
    )
    await state.set_state(ChartStates.selecting_period)


@router.callback_query(F.data == "chart_cancel", ChartStates)
async def chart_cancel(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart cancellation."""
    await callback.message.edit_text(
        "❌ Генерация графика отменена.",
        reply_markup=None
    )
    await state.clear()
    await callback.answer()


@router.callback_query(F.data.startswith("chart_period_"), ChartStates.selecting_period)
async def chart_select_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart period selection."""
    period = callback.data.replace("chart_period_", "")

    await state.update_data(chart_period=period)
    await callback.message.edit_text(
        f"📊 <b>Период: {period == 'week' and 'Неделя' or 'Месяц'}</b>\n\n"
        "Выберите тип графика:",
        parse_mode="HTML",
        reply_markup=get_chart_type_keyboard()
    )
    await state.set_state(ChartStates.selecting_type)
    await callback.answer()


@router.callback_query(F.data == "chart_back_period", ChartStates.selecting_type)
async def chart_back_period(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle return to period selection."""
    await callback.message.edit_text(
        "📊 <b>Генерация графиков</b>\n\n"
        "Выберите период для анализа:",
        parse_mode="HTML",
        reply_markup=get_chart_period_keyboard()
    )
    await state.set_state(ChartStates.selecting_period)
    await callback.answer()


@router.callback_query(F.data.startswith("chart_type_"), ChartStates.selecting_type)
async def chart_generate(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle chart type selection and generate the chart."""
    chart_type = callback.data.replace("chart_type_", "")
    data = await state.get_data()
    period = data.get('chart_period', 'week')

    await callback.answer("⏳ Генерирую график...")

    # Get expenses for the period
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

        if period == 'week':
            week_start = datetime.utcnow() - timedelta(days=datetime.utcnow().weekday())
            week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
            expenses = await expense_manager.get_expenses_by_period(
                session, user.id, week_start
            )
        else:  # month
            month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            expenses = await expense_manager.get_expenses_by_period(
                session, user.id, month_start
            )

    if not expenses:
        await callback.message.edit_text(
            f"📭 За {'этот период' if period == 'week' else 'этот месяц'} расходов нет.",
            reply_markup=None
        )
        await state.clear()
        return

    # Generate chart
    file_path = None
    try:
        if chart_type == 'bar':
            file_path = await chart_service.generate_stacked_bar_chart(
                expenses, period, categories
            )
        elif chart_type == 'line':
            file_path = await chart_service.generate_line_chart(expenses)
        elif chart_type == 'pie':
            file_path = await chart_service.generate_pie_chart(expenses, categories)

        if file_path and os.path.exists(file_path):
            # Send photo
            photo = FSInputFile(file_path)
            await bot.send_photo(
                callback.message.chat.id,
                photo,
                caption=f"📊 График: {chart_type == 'bar' and 'Гистограмма' or chart_type == 'line' and 'Динамика' or 'Распределение'}"
            )

            # Delete the message with keyboard
            await callback.message.delete()

        else:
            await callback.message.edit_text(
                "❌ Не удалось сгенерировать график.",
                reply_markup=None
            )

    except Exception as e:
        logger.error(f"Error generating chart: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка при генерации графика.",
            reply_markup=None
        )
    finally:
        # Clean up temp file
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

    await state.clear()


# =============================================================================
# Export Command
# =============================================================================

@router.message(Command("export"))
async def cmd_export(message: types.Message) -> None:
    """Handle /export command - generate and send PDF report."""
    status_msg = await message.answer("⏳ Генерирую PDF отчет...")

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )

        # Get all expenses ordered by date (oldest first)
        result = await session.execute(
            select(Expense).where(
                Expense.user_id == user.id
            ).order_by(Expense.created_at)
        )
        expenses = list(result.scalars().all())

    if not expenses:
        await status_msg.edit_text("📭 У вас пока нет расходов для экспорта.")
        return

    # Generate PDF
    file_path = None
    try:
        file_path = await export_service.generate_pdf_report(
            expenses,
            message.from_user.username
        )

        if file_path and os.path.exists(file_path):
            # Send document
            document = FSInputFile(file_path)
            total = sum(e.amount for e in expenses)
            await bot.send_document(
                message.chat.id,
                document,
                caption=f"📊 Отчет о расходах\n\n💰 Всего записей: {len(expenses)}\n💵 Общая сумма: {total:.2f} ₽"
            )
            await status_msg.delete()
        else:
            await status_msg.edit_text("❌ Не удалось сгенерировать PDF.")

    except Exception as e:
        logger.error(f"Error exporting to PDF: {e}")
        await status_msg.edit_text("❌ Произошла ошибка при экспорте.")
    finally:
        # Clean up temp file
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass


# =============================================================================
# Text Message Handler (Direct Expense Entry)
# =============================================================================

@router.message(F.text, F.content_type == "text")
async def handle_text_message(message: types.Message) -> None:
    """Handle text messages as expense entries."""
    # Skip if this is a command
    if message.text.startswith('/'):
        return

    user_input = message.text.strip()

    # Skip if too short or doesn't contain numbers
    if len(user_input) < 3 or not any(c.isdigit() for c in user_input):
        return

    await message.answer("⏳ Обрабатываю...")

    # Get user categories
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await message.answer(
            "❌ У вас нет категорий.\n\n"
            "Сначала создайте категории через команду /categories"
        )
        return

    # Process with AI
    result = await ai_processor.extract_expense(user_input, categories)

    if not result:
        await message.answer(
            "❌ Не удалось распознать расход.\n\n"
            "Пожалуйста, укажите сумму и описание.\n"
            "Пример: \"500 рублей на обед\""
        )
        return

    # Save expense
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )

        await expense_manager.add_expense(
            session, user.id,
            result['amount'],
            result['category'],
            result['description'],
            user_input
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} ₽\n"
        f"🏷️ Категория: {html_escape(result['category'])}\n"
        f"📝 Описание: {html_escape(result['description'])}"
    )
    await message.answer(response, parse_mode="HTML")


# =============================================================================
# Voice Message Handler
# =============================================================================

@router.message(F.content_type == "voice")
async def handle_voice_message(message: types.Message, state: FSMContext) -> None:
    """Handle voice messages for expense entry."""
    await message.answer("🎤 Обрабатываю голосовое сообщение...")

    # Download voice file
    file_id = message.voice.file_id
    file = await bot.get_file(file_id)
    file_path = file.file_path

    # Create temp directory if it doesn't exist
    os.makedirs("/tmp/voice", exist_ok=True)
    local_file_path = f"/tmp/voice/{file_id}.ogg"

    try:
        await bot.download_file(file_path, local_file_path)

        # Transcribe
        await message.answer("🔊 Распознаю текст...")
        transcription = await transcription_service.transcribe(local_file_path)

        if not transcription:
            await message.answer("❌ Не удалось распознать текст. Попробуйте еще раз.")
            return

        # Store transcription in state
        await state.update_data(transcription=transcription)

        # Show transcription and ask for confirmation
        response = (
            f"🗣️ <b>Распознанный текст:</b>\n\n"
            f"\"{html_escape(transcription)}\"\n\n"
            f"Все верно?"
        )
        await message.answer(response, parse_mode="HTML", reply_markup=get_confirmation_keyboard())
        await state.set_state(ExpenseStates.confirming_transcription)

    except Exception as e:
        logger.error(f"Error processing voice message: {e}")
        await message.answer("❌ Произошла ошибка при обработке голосового сообщения.")
    finally:
        # Clean up temp file
        if os.path.exists(local_file_path):
            os.remove(local_file_path)


# =============================================================================
# Callback Query Handlers
# =============================================================================

@router.callback_query(F.data == "confirm_transcription_true", ExpenseStates.confirming_transcription)
async def confirm_transcription_true(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmation of transcription - proceed to expense extraction."""
    data = await state.get_data()
    transcription = data.get('transcription', '')

    if not transcription:
        await callback.message.edit_text("❌ Ошибка: текст не найден.")
        await state.clear()
        return

    await callback.message.edit_text("⏳ Извлекаю информацию о расходе...")

    # Get user categories
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await callback.message.edit_text(
            "❌ У вас нет категорий.\n\n"
            "Сначала создайте категории через команду /categories"
        )
        await state.clear()
        return

    # Process with AI
    result = await ai_processor.extract_expense(transcription, categories)

    if not result:
        await callback.message.edit_text(
            "❌ Не удалось распознать расход.\n\n"
            "Попробуйте переформулировать или ввести текстом."
        )
        await state.clear()
        return

    # Store result in state
    await state.update_data(
        amount=result['amount'],
        category=result['category'],
        description=result['description'],
        raw_input=transcription
    )

    # Show extracted data and ask for confirmation
    response = (
        f"📊 <b>Распознанный расход:</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} ₽\n"
        f"🏷️ Категория: {html_escape(result['category'])}\n"
        f"📝 Описание: {html_escape(result['description'])}\n\n"
        f"Сохранить?"
    )
    await callback.message.edit_text(response, parse_mode="HTML", reply_markup=get_expense_confirmation_keyboard())
    await state.set_state(ExpenseStates.correcting_expense)
    await callback.answer()


@router.callback_query(F.data == "confirm_transcription_false", ExpenseStates.confirming_transcription)
async def confirm_transcription_false(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle rejection of transcription - ask user to input correct text."""
    await callback.message.edit_text(
        "✏️ <b>Введите правильный текст</b>\n\n"
        "Напишите, что именно вы потратили:\n"
        "Пример: \"500 рублей на обед\"",
        parse_mode="HTML"
    )
    await state.set_state(ExpenseStates.waiting_transcription)
    await callback.answer()


@router.callback_query(F.data == "save_expense_true", ExpenseStates.correcting_expense)
async def save_expense_true(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle confirmation to save expense."""
    data = await state.get_data()

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )

        await expense_manager.add_expense(
            session, user.id,
            data['amount'],
            data['category'],
            data['description'],
            data.get('raw_input', '')
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {data['amount']:.0f} ₽\n"
        f"🏷️ Категория: {html_escape(data['category'])}\n"
        f"📝 Описание: {html_escape(data['description'])}"
    )
    await callback.message.edit_text(response, parse_mode="HTML")
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "save_expense_false", ExpenseStates.correcting_expense)
async def save_expense_false(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle rejection of expense - show category keyboard for correction."""
    # Get user categories
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    await callback.message.edit_text(
        "🏷️ <b>Выберите правильную категорию:</b>",
        parse_mode="HTML",
        reply_markup=get_category_keyboard(categories)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("category_"), ExpenseStates.correcting_expense)
async def select_category(callback: types.CallbackQuery, state: FSMContext) -> None:
    """Handle category selection and save expense."""
    category = callback.data.replace("category_", "")

    data = await state.get_data()
    data['category'] = category
    await state.update_data(category=category)

    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name
        )

        await expense_manager.add_expense(
            session, user.id,
            data['amount'],
            category,
            data['description'],
            data.get('raw_input', '')
        )

    response = (
        f"✅ <b>Расход сохранен!</b>\n\n"
        f"💰 Сумма: {data['amount']:.0f} ₽\n"
        f"🏷️ Категория: {category}\n"
        f"📝 Описание: {data['description']}"
    )
    await callback.message.edit_text(response, parse_mode="HTML")
    await state.clear()
    await callback.answer()


# =============================================================================
# Manual Text Input (After Voice Transcription Correction)
# =============================================================================

@router.message(ExpenseStates.waiting_transcription)
async def handle_manual_input(message: types.Message, state: FSMContext) -> None:
    """Handle manual text input after user rejected transcription."""
    user_input = message.text.strip()

    await message.answer("⏳ Обрабатываю...")

    # Get user categories
    async with async_session_maker() as session:
        user = await get_or_create_user(
            session, message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        )
        categories = await category_manager.get_user_categories(session, user.id)

    if not categories:
        await message.answer(
            "❌ У вас нет категорий.\n\n"
            "Сначала создайте категории через команду /categories"
        )
        await state.clear()
        return

    # Process with AI
    result = await ai_processor.extract_expense(user_input, categories)

    if not result:
        await message.answer(
            "❌ Не удалось распознать расход.\n\n"
            "Пожалуйста, укажите сумму и описание.\n"
            "Пример: \"500 рублей на обед\""
        )
        await state.clear()
        return

    # Store result in state
    await state.update_data(
        amount=result['amount'],
        category=result['category'],
        description=result['description'],
        raw_input=user_input
    )

    # Show extracted data and ask for confirmation
    response = (
        f"📊 <b>Распознанный расход:</b>\n\n"
        f"💰 Сумма: {result['amount']:.0f} ₽\n"
        f"🏷️ Категория: {result['category']}\n"
        f"📝 Описание: {result['description']}\n\n"
        f"Сохранить?"
    )
    await message.answer(response, parse_mode="HTML", reply_markup=get_expense_confirmation_keyboard())
    await state.set_state(ExpenseStates.correcting_expense)


# =============================================================================
# Main Entry Point
# =============================================================================

async def main() -> None:
    """Main entry point for the bot."""
    # Initialize database
    await init_database()

    # Register auth middleware
    dp.message.middleware(auth_middleware)
    dp.callback_query.middleware(auth_middleware)

    # Include router
    dp.include_router(router)

    # Get bot info
    bot_info = await bot.get_me()
    logger.info(f"Bot started: @{bot_info.username}")

    # Start polling
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
