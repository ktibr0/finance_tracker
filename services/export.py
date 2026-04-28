"""PDF export service using ReportLab."""

import calendar
import logging
import os
from datetime import datetime, date, timedelta
from html import escape as html_escape
from typing import Dict, List, Optional, Tuple

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from db.engine import async_session_maker
from managers.expense import expense_manager
from managers.income import income_manager
from managers.scheduled_payment import scheduled_payment_manager

logger = logging.getLogger(__name__)

MONTH_NAMES = {
    1: 'Январь', 2: 'Февраль', 3: 'Март', 4: 'Апрель',
    5: 'Май', 6: 'Июнь', 7: 'Июль', 8: 'Август',
    9: 'Сентябрь', 10: 'Октябрь', 11: 'Ноябрь', 12: 'Декабрь'
}

WEEKDAY_NAMES = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']


class ExportService:
    """Service for exporting expenses and incomes to PDF."""

    def __init__(self):
        try:
            font_paths = [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
                '/usr/share/fonts/truetype/freefont/FreeSans.ttf',
                '/usr/share/fonts/TTF/DejaVuSans.ttf',
                '/app/fonts/DejaVuSans.ttf',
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
        expenses: list,
        username: Optional[str] = None,
        incomes: Optional[list] = None,
        currency: str = "₽"
    ) -> Optional[str]:
        """Generate a PDF report of all expenses and incomes."""
        if incomes is None:
            incomes = []

        if not expenses and not incomes:
            return None

        try:
            os.makedirs("/tmp/exports", exist_ok=True)
            file_path = f"/tmp/exports/expenses_{datetime.now().timestamp()}.pdf"

            doc = SimpleDocTemplate(
                file_path, pagesize=landscape(A3),
                rightMargin=1*cm, leftMargin=1*cm,
                topMargin=1*cm, bottomMargin=1*cm
            )

            elements = []
            font_name = 'Cyrillic' if 'Cyrillic' in pdfmetrics.getRegisteredFontNames() else 'Helvetica'

            user_label = f"@{username}" if username else "Пользователь"
            title_style = ParagraphStyle(
                'CustomTitle', parent=getSampleStyleSheet()['Heading1'],
                fontName=font_name, fontSize=18,
                textColor=colors.HexColor('#2E86AB'), alignment=1
            )
            elements.append(Paragraph(f"📊 Отчет о расходах и доходах: {user_label}", title_style))
            elements.append(Spacer(1, 0.5*cm))

            # Date range from both datasets
            all_dates = [e.created_at for e in expenses] + [i.created_at for i in incomes]
            date_min = min(all_dates).strftime('%d.%m.%Y')
            date_max = max(all_dates).strftime('%d.%m.%Y')

            expense_total = sum(e.amount for e in expenses)
            income_total = sum(i.amount for i in incomes)
            balance = income_total - expense_total
            balance_sign = "+" if balance >= 0 else ""

            summary_style = ParagraphStyle('Summary', fontName=font_name, fontSize=11, alignment=1)
            elements.append(Paragraph(
                f"<b>Расходы:</b> {len(expenses)} записей / {expense_total:.2f} {currency} | "
                f"<b>Доходы:</b> {len(incomes)} записей / {income_total:.2f} {currency} | "
                f"<b>Баланс:</b> {balance_sign}{balance:.2f} {currency} | "
                f"<b>Период:</b> {date_min} - {date_max}",
                summary_style
            ))
            elements.append(Spacer(1, 0.5*cm))

            # Expenses table
            if expenses:
                section_style = ParagraphStyle(
                    'SectionTitle', fontName=font_name, fontSize=14,
                    textColor=colors.HexColor('#2E86AB')
                )
                elements.append(Paragraph("📉 Расходы", section_style))
                elements.append(Spacer(1, 0.3*cm))

                table_data = [['Дата', 'Категория', f'Сумма ({currency})', 'Описание']]
                for e in expenses:
                    date_str = e.created_at.strftime('%d.%m.%Y %H:%M')
                    table_data.append([
                        date_str, html_escape(e.category),
                        f"{e.amount:.2f}", html_escape(e.description or '-')
                    ])

                table = Table(table_data, repeatRows=1)
                table_style = TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2E86AB')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, -1), font_name),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('FONTSIZE', (0, 1), (-1, -1), 9),
                ])
                table.setStyle(table_style)

                for i in range(1, len(table_data)):
                    if i % 2 == 0:
                        table.setStyle(TableStyle([
                            ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F0F0F0'))
                        ]))

                elements.append(table)
                elements.append(Spacer(1, 0.5*cm))

            # Incomes table
            if incomes:
                section_style_green = ParagraphStyle(
                    'SectionTitleGreen', fontName=font_name, fontSize=14,
                    textColor=colors.HexColor('#2E8B57')
                )
                elements.append(Paragraph("📈 Доходы", section_style_green))
                elements.append(Spacer(1, 0.3*cm))

                income_table_data = [['Дата', 'Источник', f'Сумма ({currency})', 'Описание']]
                for i in incomes:
                    date_str = i.created_at.strftime('%d.%m.%Y %H:%M')
                    income_table_data.append([
                        date_str, html_escape(i.source),
                        f"{i.amount:.2f}", html_escape(i.description or '-')
                    ])

                income_table = Table(income_table_data, repeatRows=1)
                income_table_style = TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2E8B57')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, -1), font_name),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F0FFF0')),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('FONTSIZE', (0, 1), (-1, -1), 9),
                ])
                income_table.setStyle(income_table_style)

                for i in range(1, len(income_table_data)):
                    if i % 2 == 0:
                        income_table.setStyle(TableStyle([
                            ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#E8F5E9'))
                        ]))

                elements.append(income_table)
                elements.append(Spacer(1, 0.5*cm))

            # Balance summary
            balance_color = '#2E8B57' if balance >= 0 else '#CC0000'
            balance_style = ParagraphStyle(
                'BalanceStyle', fontName=font_name, fontSize=13,
                textColor=colors.HexColor(balance_color), alignment=1
            )
            elements.append(Spacer(1, 0.3*cm))
            elements.append(Paragraph(
                f"<b>Итого:</b> Расходы {expense_total:.2f} {currency} | Доходы {income_total:.2f} {currency} | "
                f"<b>Баланс: {balance_sign}{balance:.2f} {currency}</b>",
                balance_style
            ))

            doc.build(elements)
            return file_path

        except Exception as e:
            logger.error(f"Error generating PDF: {e}")
            return None

    # ------------------------------------------------------------------ #
    #  Budget grid report (/budget)
    # ------------------------------------------------------------------ #

    @staticmethod
    def _get_weeks(year: int, month: int) -> List[Tuple[int, int]]:
        """Partition month days into calendar weeks (Mon-Sun).

        First week starts on the 1st and ends on the first Sunday.
        Subsequent weeks are Mon-Sun. Last week may be shorter.
        """
        days_in_month = calendar.monthrange(year, month)[1]
        first_weekday = date(year, month, 1).weekday()  # Monday=0 .. Sunday=6

        weeks = []
        # First week: from 1st to first Sunday (weekday 6)
        first_sunday = 1 + (6 - first_weekday)
        weeks.append((1, first_sunday))

        # Subsequent full weeks: Mon-Sun
        start = first_sunday + 1
        while start <= days_in_month:
            end = min(start + 6, days_in_month)
            weeks.append((start, end))
            start = end + 1
        return weeks

    @staticmethod
    def _get_payment_occurrences_in_month(
        payment, today: date, days_in_month: int
    ) -> List[int]:
        """Calculate all occurrences of a scheduled payment within the month."""
        npd = payment.next_payment_date
        if isinstance(npd, datetime):
            npd = npd.date()
        year, month = today.year, today.month
        occurrences: List[int] = []

        if payment.period is None:
            # One-time: only if it falls in this month
            if npd.year == year and npd.month == month:
                occurrences.append(npd.day)
        elif payment.period == 'daily':
            # Every day from npd onward within the month
            if npd.year == year and npd.month == month:
                start_day = npd.day
            elif npd < date(year, month, 1):
                start_day = 1
            else:
                return occurrences
            for d in range(start_day, days_in_month + 1):
                occurrences.append(d)
        elif payment.period == 'weekly':
            if npd.year == year and npd.month == month:
                d = npd.day
            elif npd < date(year, month, 1):
                # Find first occurrence: anchor weekday in this month
                anchor_wd = npd.weekday()
                first = date(year, month, 1)
                diff = (anchor_wd - first.weekday()) % 7
                d = 1 + diff
            else:
                return occurrences
            while d <= days_in_month:
                occurrences.append(d)
                d += 7
        elif payment.period == 'monthly':
            target_day = min(npd.day, days_in_month)
            # Always add the target day in this month (scheduled = expected)
            occurrences.append(target_day)
        elif payment.period == 'yearly':
            if npd.month == month:
                occurrences.append(min(npd.day, days_in_month))

        return occurrences

    async def generate_budget_report(
        self,
        user_id: int,
        username: Optional[str] = None,
        today: Optional[date] = None,
        currency: str = "₽",
    ) -> Optional[str]:
        """Generate a monthly budget grid PDF (landscape A3)."""
        if today is None:
            today = date.today()

        try:
            # --- date boundaries ---
            days_in_month = calendar.monthrange(today.year, today.month)[1]
            dt_start = datetime(today.year, today.month, 1)
            dt_end = datetime(
                today.year, today.month, days_in_month
            ) + timedelta(days=1)  # exclusive upper bound

            # --- fetch data ---
            async with async_session_maker() as session:
                expenses_by_cat = await expense_manager.get_expenses_daily_by_category(
                    session, user_id, dt_start, dt_end
                )
                incomes_by_src = await income_manager.get_incomes_daily_by_source(
                    session, user_id, dt_start, dt_end
                )
                total_income_before = await income_manager.get_total_income_before(
                    session, user_id, dt_start
                )
                total_expenses_before = await expense_manager.get_total_expenses_before(
                    session, user_id, dt_start
                )
                scheduled = await scheduled_payment_manager.get_active_payments_for_user(
                    session, user_id
                )

            starting_balance = total_income_before - total_expenses_before

            # --- planned data (future days only) ---
            planned_expenses: Dict[str, Dict[int, float]] = {}
            planned_incomes: Dict[str, Dict[int, float]] = {}

            for sp in scheduled:
                occ_days = self._get_payment_occurrences_in_month(sp, today, days_in_month)
                for d in occ_days:
                    if d <= today.day:
                        continue  # only future
                    bucket = planned_expenses if sp.payment_type == 'expense' else planned_incomes
                    key = sp.category or ("Другие" if sp.payment_type == 'expense' else "Другое")
                    bucket.setdefault(key, {})[d] = bucket.get(key, {}).get(d, 0) + sp.amount

            # --- collect all unique categories / sources ---
            all_expense_cats = sorted(set(
                list(expenses_by_cat.keys()) + list(planned_expenses.keys())
            ))
            all_income_srcs = sorted(set(
                list(incomes_by_src.keys()) + list(planned_incomes.keys())
            ))

            # --- helper: get amount for a cell ---
            def get_expense(cat: str, day: int) -> float:
                if day <= today.day:
                    return expenses_by_cat.get(cat, {}).get(day, 0)
                return planned_expenses.get(cat, {}).get(day, 0)

            def get_income(src: str, day: int) -> float:
                if day <= today.day:
                    return incomes_by_src.get(src, {}).get(day, 0)
                return planned_incomes.get(src, {}).get(day, 0)

            # --- daily aggregates ---
            daily_income = {
                d: sum(get_income(s, d) for s in all_income_srcs)
                for d in range(1, days_in_month + 1)
            }
            daily_expense = {
                d: sum(get_expense(c, d) for c in all_expense_cats)
                for d in range(1, days_in_month + 1)
            }

            # --- running balance ---
            balance_end: Dict[int, float] = {}
            running = starting_balance
            for d in range(1, days_in_month + 1):
                running += daily_income[d] - daily_expense[d]
                balance_end[d] = running

            balance_start: Dict[int, float] = {}
            for d in range(1, days_in_month + 1):
                balance_start[d] = starting_balance if d == 1 else balance_end[d - 1]

            # --- weeks ---
            weeks = self._get_weeks(today.year, today.month)

            # --- column index map ---
            # Each entry: (day_number | None, is_itogo, col_index)
            cols: List[Tuple[Optional[int], bool, int]] = []
            idx = 1  # col 0 = label
            for ws, we in weeks:
                for d in range(ws, we + 1):
                    cols.append((d, False, idx))
                    idx += 1
                cols.append((None, True, idx))  # itogo
                idx += 1
            total_cols = idx
            month_col = idx  # column index for monthly total
            total_cols += 1  # +1 for the month total column

            # --- formatting helpers ---
            def fmt(val: float) -> str:
                if val == 0:
                    return ""

                k = round(val) / 1000

                # формат с разделителями тысяч
                s = f"{k:,.1f}"

                # убираем .0
                if s.endswith(".0"):
                    s = s[:-2]

                # заменяем запятую на пробел (русский стиль)
                s = s.replace(",", " ")

                return s

            def build_row(
                label: str,
                day_func,
                itogo_from_sum: bool = True,
            ) -> List[str]:
                row = [label]
                week_sum = 0.0
                month_sum = 0.0
                for day, is_itogo, _ in cols:
                    if is_itogo:
                        row.append(fmt(week_sum) if itogo_from_sum else "")
                        month_sum += week_sum
                        week_sum = 0.0
                    else:
                        val = day_func(day)
                        week_sum += val
                        row.append(fmt(val))
                # Monthly total
                row.append(fmt(month_sum) if itogo_from_sum else "")
                return row

            # --- build table_data ---
            font_name = 'Cyrillic' if 'Cyrillic' in pdfmetrics.getRegisteredFontNames() else 'Helvetica'

            table_data: List[List[str]] = []

            # Row 0: week header (spans)
            week_header = [""] + [""] * (total_cols - 1)
            week_header[month_col] = "Мес"
            col_off = 1
            for wi, (ws, we) in enumerate(weeks):
                week_header[col_off] = f"{ws}-{we}"
                col_off += (we - ws + 1) + 1  # days + itogo
            table_data.append(week_header)

            # Row 1: weekday abbreviations
            wd_header = [""]
            for ws, we in weeks:
                for d in range(ws, we + 1):
                    wd = date(today.year, today.month, d).weekday()
                    wd_header.append(WEEKDAY_NAMES[wd])
                wd_header.append("")  # Ит col — no weekday
            wd_header.append("")  # Мес col
            table_data.append(wd_header)

            # Row 2: day number header
            day_header = [""]
            for ws, we in weeks:
                for d in range(ws, we + 1):
                    day_header.append(str(d))
                day_header.append("Ит")
            day_header.append("Мес")
            table_data.append(day_header)

            # Row 2: Остаток на начало
            row_idx_balance_start = len(table_data)
            table_data.append(build_row(
                "Остаток на начало",
                lambda d: balance_start[d],
            ))

            # Income rows
            row_idx_income_start = len(table_data)
            for src in all_income_srcs:
                table_data.append(build_row(
                    src, lambda d, s=src: get_income(s, d)
                ))

            # Итого поступления
            row_idx_total_income = len(table_data)
            table_data.append(build_row(
                "Итого поступления",
                lambda d: daily_income[d],
            ))

            # Expense rows
            row_idx_expense_start = len(table_data)
            for cat in all_expense_cats:
                table_data.append(build_row(
                    cat, lambda d, c=cat: get_expense(c, d)
                ))

            # Итого расходы
            row_idx_total_expense = len(table_data)
            table_data.append(build_row(
                "Итого расходы",
                lambda d: daily_expense[d],
            ))

            # Остаток на конец
            row_idx_balance_end = len(table_data)
            table_data.append(build_row(
                "Остаток на конец",
                lambda d: balance_end[d],
            ))

            # --- column widths ---
            page_w = landscape(A3)[0]  # 841.89
            margin = 0.5 * cm
            label_w = 110
            remaining = page_w - 2 * margin - label_w
            n_data_cols = days_in_month + len(weeks) + 1  # +1 for month total
            cell_w = remaining / n_data_cols

            col_widths = [label_w]
            for ws, we in weeks:
                for _ in range(we - ws + 1):
                    col_widths.append(cell_w)
                col_widths.append(cell_w)  # itogo
            col_widths.append(cell_w)  # month total

            # --- colours ---
            C_HEADER = colors.HexColor('#2E86AB')
            C_HEADER2 = colors.HexColor('#4BA3C7')
            C_TODAY = colors.HexColor('#D5D5D5')
            C_ITOGO = colors.HexColor('#EBEBEB')
            C_MONTH = colors.HexColor('#CFD8DC')
            C_MONTH_HEADER = colors.HexColor('#607D8B')
            C_DARK_TEXT = colors.HexColor('#333333')
            C_INCOME = colors.HexColor('#E8F5E9')
            C_TOTAL_INCOME = colors.HexColor('#C8E6C9')
            C_EXPENSE = colors.HexColor('#FFF3E0')
            C_TOTAL_EXPENSE = colors.HexColor('#FFE0B2')
            C_BALANCE = colors.HexColor('#E3F2FD')
            C_PLANNED_TEXT = colors.HexColor('#1565C0')
            C_GRID = colors.HexColor('#BBBBBB')

            style_cmds = [
                # --- базовое ---
                ('FONTNAME', (0, 0), (-1, -1), font_name),

                # размеры шрифтов
                ('FONTSIZE', (0, 0), (-1, -1), 7),
                ('FONTSIZE', (0, 0), (-1, 2), 8),  # 3 header rows larger

                # --- выравнивание ---
                # заголовки (3 строки)
                ('ALIGN', (1, 0), (-1, 2), 'CENTER'),

                # цифры (все данные)
                ('ALIGN', (1, 3), (-1, -1), 'RIGHT'),

                # первый столбец (названия)
                ('ALIGN', (0, 0), (0, -1), 'LEFT'),

                # вертикально всё по центру
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

                # --- отступы (важно!) ---
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (1, 3), (-1, -1), 2),

                # --- сетка ---
                ('GRID', (0, 0), (-1, -1), 0.5, C_GRID),

                # --- заголовки ---
                ('BACKGROUND', (0, 0), (-1, 0), C_HEADER),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),

                ('BACKGROUND', (0, 1), (-1, 1), C_HEADER2),
                ('TEXTCOLOR', (0, 1), (-1, 1), colors.white),

                ('BACKGROUND', (0, 2), (-1, 2), C_HEADER2),
                ('TEXTCOLOR', (0, 2), (-1, 2), colors.white),

                # --- выделение ключевых строк ---
                ('BACKGROUND', (0, row_idx_balance_start), (-1, row_idx_balance_start), C_BALANCE),
                ('BACKGROUND', (0, row_idx_total_income), (-1, row_idx_total_income), C_TOTAL_INCOME),
                ('BACKGROUND', (0, row_idx_total_expense), (-1, row_idx_total_expense), C_TOTAL_EXPENSE),
                ('BACKGROUND', (0, row_idx_balance_end), (-1, row_idx_balance_end), C_BALANCE),

                # жирнее/крупнее итоги
                ('FONTSIZE', (0, row_idx_total_income), (-1, row_idx_total_income), 8),
                ('FONTSIZE', (0, row_idx_total_expense), (-1, row_idx_total_expense), 8),
                ('FONTSIZE', (0, row_idx_balance_end), (-1, row_idx_balance_end), 8),
            ]

            # week header SPANs
            col_off = 1
            for ws, we in weeks:
                span_len = (we - ws + 1) + 1  # days + itogo
                style_cmds.append(('SPAN', (col_off, 0), (col_off + span_len - 1, 0)))
                col_off += span_len
            # вертикальные разделители недель
            for day, is_itogo, cidx in cols:
                if is_itogo:
                    style_cmds.append(
                        ('LINEAFTER', (cidx, 0), (cidx, len(table_data) - 1), 1.2, colors.black)
                    )
            # section backgrounds
            style_cmds.append(('BACKGROUND', (0, row_idx_balance_start), (-1, row_idx_balance_start), C_BALANCE))
            for r in range(row_idx_income_start, row_idx_total_income):
                style_cmds.append(('BACKGROUND', (0, r), (-1, r), C_INCOME))
            style_cmds.append(('BACKGROUND', (0, row_idx_total_income), (-1, row_idx_total_income), C_TOTAL_INCOME))
            for r in range(row_idx_expense_start, row_idx_total_expense):
                style_cmds.append(('BACKGROUND', (0, r), (-1, r), C_EXPENSE))
            style_cmds.append(('BACKGROUND', (0, row_idx_total_expense), (-1, row_idx_total_expense), C_TOTAL_EXPENSE))
            style_cmds.append(('BACKGROUND', (0, row_idx_balance_end), (-1, row_idx_balance_end), C_BALANCE))

            # bold totals
            for r in (row_idx_balance_start, row_idx_total_income,
                      row_idx_total_expense, row_idx_balance_end):
                style_cmds.append(('FONTSIZE', (0, r), (-1, r), 7))

            # today column highlight
            for day, is_itogo, cidx in cols:
                if day == today.day and not is_itogo:
                    style_cmds.append(('BACKGROUND', (cidx, 1), (cidx, len(table_data) - 1), C_TODAY))

            # itogo column backgrounds + dark text for contrast
            for day, is_itogo, cidx in cols:
                if is_itogo:
                    style_cmds.append(('BACKGROUND', (cidx, 1), (cidx, len(table_data) - 1), C_ITOGO))
                    # Dark text in itogo headers instead of invisible white-on-gray
                    style_cmds.append(('TEXTCOLOR', (cidx, 0), (cidx, 0), C_DARK_TEXT))
                    style_cmds.append(('TEXTCOLOR', (cidx, 1), (cidx, 1), C_DARK_TEXT))
                    style_cmds.append(('TEXTCOLOR', (cidx, 2), (cidx, 2), C_DARK_TEXT))

            # month total column styling
            style_cmds.append(('BACKGROUND', (month_col, 0), (month_col, 0), C_MONTH_HEADER))
            style_cmds.append(('TEXTCOLOR', (month_col, 0), (month_col, 0), colors.white))
            style_cmds.append(('BACKGROUND', (month_col, 1), (month_col, 1), C_MONTH_HEADER))
            style_cmds.append(('TEXTCOLOR', (month_col, 1), (month_col, 1), colors.white))
            style_cmds.append(('BACKGROUND', (month_col, 2), (month_col, 2), C_MONTH_HEADER))
            style_cmds.append(('TEXTCOLOR', (month_col, 2), (month_col, 2), colors.white))
            style_cmds.append(('BACKGROUND', (month_col, 3), (month_col, len(table_data) - 1), C_MONTH))
            # thick left border to separate month total from last week itogo
            style_cmds.append(
                ('LINEBEFORE', (month_col, 0), (month_col, len(table_data) - 1), 1.5, colors.black)
            )

            # future days: planned text colour for expense + total rows
            for day, is_itogo, cidx in cols:
                if is_itogo or day is None:
                    continue
                if day > today.day:
                    # expense category rows
                    for r in range(row_idx_expense_start, row_idx_total_expense + 1):
                        style_cmds.append(('TEXTCOLOR', (cidx, r), (cidx, r), C_PLANNED_TEXT))
                    # income source rows
                    for r in range(row_idx_income_start, row_idx_total_income + 1):
                        style_cmds.append(('TEXTCOLOR', (cidx, r), (cidx, r), C_PLANNED_TEXT))
                    # balance rows
                    for r in (row_idx_balance_start, row_idx_balance_end):
                        style_cmds.append(('TEXTCOLOR', (cidx, r), (cidx, r), C_PLANNED_TEXT))

            # --- build PDF ---
            os.makedirs("/tmp/exports", exist_ok=True)
            file_path = f"/tmp/exports/budget_{datetime.now().timestamp()}.pdf"

            doc = SimpleDocTemplate(
                file_path, pagesize=landscape(A3),
                rightMargin=margin, leftMargin=margin,
                topMargin=margin, bottomMargin=margin,
            )

            elements = []
            user_label = f"@{username}" if username else ""
            title_style = ParagraphStyle(
                'BudgetTitle', fontName=font_name, fontSize=9,
                textColor=C_HEADER, alignment=1,
            )
            title = f"Бюджет: {MONTH_NAMES[today.month]} {today.year}  (тыс. {currency})"
            if user_label:
                title += f"  —  {user_label}"
            elements.append(Paragraph(title, title_style))
            elements.append(Spacer(1, 0.2 * cm))

            legend_style = ParagraphStyle('Legend', fontName=font_name, fontSize=6)
            elements.append(Paragraph(
                f"Суммы в тыс. {currency} | Серый столбец — сегодня | "
                "<font color='#1565C0'>Синий текст</font> — плановые данные | "
                "Ит — итого за неделю | Мес — итого за месяц",
                legend_style,
            ))
            elements.append(Spacer(1, 0.15 * cm))

            tbl = Table(table_data, colWidths=col_widths, repeatRows=3)
            tbl.setStyle(TableStyle(style_cmds))
            elements.append(tbl)

            doc.build(elements)
            return file_path

        except Exception as e:
            logger.error(f"Error generating budget PDF: {e}", exc_info=True)
            return None
