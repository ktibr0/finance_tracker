"""Chart generation service using matplotlib."""

import logging
import os
from collections import defaultdict
from datetime import datetime
from typing import List, Optional

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.cm as mpl_cm

logger = logging.getLogger(__name__)


class ChartService:
    """Service for generating expense charts."""

    def __init__(self):
        plt.rcParams['font.sans-serif'] = ['DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

    async def generate_stacked_bar_chart(
        self,
        expenses: list,
        period: str,
        user_categories: List[str],
        currency: str = "₽"
    ) -> Optional[str]:
        """Generate a stacked bar chart."""
        if not expenses:
            return None

        if period == 'week':
            dates = sorted(set(e.created_at.date() for e in expenses))
            date_labels = [d.strftime('%d.%m') for d in dates]
            data = {cat: [0] * len(dates) for cat in user_categories}
            for i, date in enumerate(dates):
                for e in expenses:
                    if e.created_at.date() == date and e.category in user_categories:
                        data[e.category][i] += e.amount
            x_label = "Даты"
            title = "Расходы за неделю"
        else:
            weeks = sorted(set((e.created_at.day - 1) // 7 for e in expenses))
            week_labels = [f"Неделя {w + 1}" for w in weeks]
            data = {cat: [0] * len(weeks) for cat in user_categories}
            for i, week_num in enumerate(weeks):
                for e in expenses:
                    if (e.created_at.day - 1) // 7 == week_num and e.category in user_categories:
                        data[e.category][i] += e.amount
            x_label = "Недели"
            title = "Расходы за месяц"

        data = {k: v for k, v in data.items() if sum(v) > 0}
        if not data:
            return None

        sorted_cats = sorted(data.keys(), key=lambda k: sum(data[k]), reverse=True)
        x_pos = range(len(date_labels if period == 'week' else week_labels))

        fig, ax = plt.subplots(figsize=(12, 6))
        colors = mpl_cm.tab20(range(len(sorted_cats)))

        bottom = [0] * len(x_pos)
        for i, cat in enumerate(sorted_cats):
            values = data[cat]
            ax.bar(x_pos, values, bottom=bottom, label=cat, color=colors[i], width=0.6)
            bottom = [b + v for b, v in zip(bottom, values)]

        ax.set_xlabel(x_label, fontsize=11)
        ax.set_ylabel(f'Сумма ({currency})', fontsize=11)
        ax.set_title(title, fontsize=14, fontweight='bold')
        ax.set_xticks(x_pos)
        ax.set_xticklabels(date_labels if period == 'week' else week_labels, rotation=45, ha='right')
        ax.legend(loc='upper left', bbox_to_anchor=(1, 1), fontsize=9)
        ax.grid(axis='y', alpha=0.3, linestyle='--')
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'{int(x):,}'))

        plt.tight_layout()
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/chart_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()
        return file_path

    async def generate_pie_chart(
        self,
        expenses: list,
        user_categories: List[str],
        currency: str = "₽"
    ) -> Optional[str]:
        """Generate a pie chart for category distribution."""
        if not expenses:
            return None

        category_totals = defaultdict(float)
        for e in expenses:
            if e.category in user_categories:
                category_totals[e.category] += e.amount

        if not category_totals:
            return None

        sorted_data = sorted(category_totals.items(), key=lambda x: x[1], reverse=True)

        fig, ax = plt.subplots(figsize=(10, 8))
        labels = [cat for cat, _ in sorted_data]
        sizes = [amount for _, amount in sorted_data]
        colors = mpl_cm.tab20(range(len(labels)))

        wedges, texts, autotexts = ax.pie(
            sizes, labels=labels, colors=colors, autopct='%1.1f%%',
            startangle=90, textprops={'fontsize': 10}
        )
        for autotext in autotexts:
            autotext.set_fontsize(10)
            autotext.set_fontweight('bold')

        ax.set_title('Распределение расходов по категориям', fontsize=14, fontweight='bold')
        legend_labels = [f'{cat}: {int(amount):,} {currency}' for cat, amount in sorted_data]
        ax.legend(legend_labels, loc='upper left', bbox_to_anchor=(1, 1), fontsize=9)

        plt.tight_layout()
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/pie_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()
        return file_path

    async def generate_line_chart(self, expenses: list, currency: str = "₽") -> Optional[str]:
        """Generate a line chart showing expense trend."""
        if not expenses:
            return None

        daily_totals = defaultdict(float)
        for e in expenses:
            daily_totals[e.created_at.date()] += e.amount

        if not daily_totals:
            return None

        sorted_dates = sorted(daily_totals.keys())
        amounts = [daily_totals[d] for d in sorted_dates]

        fig, ax = plt.subplots(figsize=(12, 6))
        ax.plot(range(len(sorted_dates)), amounts, marker='o', linewidth=2, markersize=6, color='#2E86AB')
        ax.fill_between(range(len(sorted_dates)), amounts, alpha=0.3, color='#2E86AB')

        date_labels = [d.strftime('%d.%m') for d in sorted_dates]
        ax.set_xticks(range(len(sorted_dates)))
        ax.set_xticklabels(date_labels, rotation=45, ha='right')
        ax.set_xlabel('Дата', fontsize=11)
        ax.set_ylabel(f'Сумма ({currency})', fontsize=11)
        ax.set_title('Динамика расходов', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3, linestyle='--')
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'{int(x):,}'))

        for i, (date, amount) in enumerate(zip(sorted_dates, amounts)):
            ax.annotate(f'{int(amount)}', (i, amount), textcoords="offset points",
                        xytext=(0, 10), ha='center', fontsize=8)

        plt.tight_layout()
        os.makedirs("/tmp/charts", exist_ok=True)
        file_path = f"/tmp/charts/line_{datetime.now().timestamp()}.png"
        plt.savefig(file_path, dpi=100, bbox_inches='tight')
        plt.close()
        return file_path
