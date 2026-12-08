from aiogram.fsm.state import State, StatesGroup


class MessageStudioStates(StatesGroup):
    editing_hub = State()
    waiting_title = State()
    waiting_text = State()
    waiting_buttons = State()
    waiting_quick_links = State()
    waiting_quick_labels = State()
    waiting_ai_text_prompt = State()
    waiting_ai_image_prompt = State()
    waiting_schedule_delay = State()
    waiting_media = State()
    selecting_destinations = State()
    waiting_template_save_title = State()
    waiting_template_title = State()
    waiting_template_text = State()
    waiting_template_buttons = State()


class RaffleStates(StatesGroup):
    waiting_channel = State()
    waiting_prize = State()
    waiting_duration = State()
