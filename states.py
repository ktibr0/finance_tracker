"""FSM state definitions for all bot flows."""

from aiogram.fsm.state import State, StatesGroup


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


class IncomeStates(StatesGroup):
    """Finite State Machine states for income entry."""
    entering_amount = State()
    selecting_source = State()
    entering_description = State()
    confirming = State()


class PaymentStates(StatesGroup):
    """Finite State Machine states for scheduled payment management."""
    selecting_type = State()
    entering_amount = State()
    entering_description = State()
    entering_date = State()
    selecting_period = State()
    selecting_category = State()
    confirming = State()


class TimezoneStates(StatesGroup):
    """Finite State Machine states for timezone selection."""
    selecting_offset = State()
    selecting_timezone = State()


class CurrencyStates(StatesGroup):
    """Finite State Machine states for currency selection."""
    selecting_currency = State()


class CorrectStates(StatesGroup):
    """Finite State Machine states for expense/income correction flow."""
    selecting_type = State()
    selecting_month = State()
    selecting_date = State()
    selecting_item = State()
    selecting_field = State()
    entering_value = State()
    selecting_category = State()
    confirming = State()


class PaymentEditStates(StatesGroup):
    """Finite State Machine states for editing existing scheduled payments."""
    selecting_field = State()
    entering_value = State()
    selecting_category = State()
    selecting_period = State()
    confirming = State()
