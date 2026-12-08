from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramAPIError
from aiogram.enums import ChatMemberStatus, ChatType

from app.bot.handlers import start, studio
from app.bot.states import MessageStudioStates
from app.db.models import UserRole
from app.db.models.message_draft import PublishAttemptStatus, PublishBatchStatus
from app.services.destinations import DestinationService
from app.services.publishing import PublishAttemptResult, PublishBatchResult, PublishingService
from app.services.studio import MessageStudioService
from app.services.users import UserIdentity, UserService


class FakeTelegramAPIError(TelegramAPIError):
    def __init__(self, message: str) -> None:
        Exception.__init__(self, message)


class FakeState:
    def __init__(self):
        self.state = None
        self.data = {}

    async def get_state(self):
        return self.state.state if hasattr(self.state, "state") else self.state

    async def set_state(self, state):
        self.state = state

    async def get_data(self):
        return dict(self.data)

    async def update_data(self, **kwargs):
        self.data.update(kwargs)

    async def clear(self):
        self.state = None
        self.data.clear()


class FakeMessage:
    def __init__(self, text=None, *, photo=None, chat_id=101):
        self.text = text
        self.photo = photo
        self.video = None
        self.document = None
        self.chat = SimpleNamespace(id=chat_id)
        self.responses = []
        self.edits = []

    async def answer(self, text, **kwargs):
        self.responses.append((text, kwargs))

    async def edit_text(self, text, **kwargs):
        self.edits.append((text, kwargs))

    async def edit_reply_markup(self, **kwargs):
        self.edits.append(("reply_markup", kwargs))


class FakeCallback:
    def __init__(self, data, message=None, bot=None, answer_error=None):
        self.data = data
        self.message = message or FakeMessage()
        self.bot = bot
        self.answers = []
        self.answer_error = answer_error

    async def answer(self, text=None, **kwargs):
        self.answers.append((text, kwargs))
        if self.answer_error is not None:
            raise self.answer_error


class FakeVerifyBot:
    id = 9001

    async def get_me(self):
        return SimpleNamespace(id=9001, is_bot=True)

    async def get_chat(self, chat_id):
        return SimpleNamespace(
            id=chat_id,
            type=ChatType.CHANNEL,
            title="Channel",
            username="channel",
            is_forum=False,
        )

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status=ChatMemberStatus.ADMINISTRATOR, can_post_messages=True)

    async def send_message(self, **kwargs):
        return SimpleNamespace(message_id=777)


def test_publish_result_formatter_stays_within_telegram_utf16_limit():
    result = PublishBatchResult(
        batch_id=1,
        batch_key="large-report",
        status=PublishBatchStatus.PARTIAL,
        replayed=False,
        attempts=[
            PublishAttemptResult(
                destination_id=index,
                title=f"Destination {index}",
                status=PublishAttemptStatus.FAILED,
                error="x" * 500,
            )
            for index in range(1, 80)
        ],
    )
    report = studio._format_batch_result(result)
    assert len(report.encode("utf-16-le")) // 2 <= 4096
    assert "مقصد دیگر" in report


@pytest.mark.asyncio
async def test_quick_link_button_wizard_colored_and_plain_modes(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    state = FakeState()
    draft = await service.create_draft(owner, title="Quick links")

    await studio.quick_buttons_start(
        FakeCallback(f"studio:quick:start:colored:{draft.id}"), owner, service, state
    )
    links_message = FakeMessage("https://example.com https://t.me/example")
    links_message.caption = None
    links_message.entities = []
    links_message.caption_entities = []
    await studio.receive_quick_links(links_message, state)
    assert len(state.data["quick_links"]) == 2
    assert "اسم دکمه‌ها" in links_message.responses[-1][0]
    labels_message = FakeMessage("ورود به سایت\nعضویت در کانال")
    await studio.receive_quick_labels(labels_message, state)
    assert state.data["quick_labels"] == ["ورود به سایت", "عضویت در کانال"]
    assert "رنگ" in labels_message.responses[-1][0]

    color_callback = FakeCallback(f"studio:quick:color:success:{draft.id}")
    await studio.quick_buttons_color(color_callback, state)
    assert state.data["quick_color"] == "success"

    layout_callback = FakeCallback(f"studio:quick:layout:2:{draft.id}")
    await studio.quick_buttons_layout(layout_callback, state)
    assert "سبز" in layout_callback.message.edits[-1][0]
    assert "2 دکمه" in layout_callback.message.edits[-1][0]

    confirm_callback = FakeCallback(f"studio:quick:confirm:{draft.id}")
    await studio.quick_buttons_confirm(confirm_callback, owner, service, state)
    saved = await service.get_draft(owner, draft.id)
    assert saved is not None
    assert len(saved.buttons) == 1
    assert len(saved.buttons[0]) == 2
    assert saved.buttons[0][0].text == "ورود به سایت"
    assert saved.buttons[0][1].text == "عضویت در کانال"
    assert saved.buttons[0][0].color.value == "green"
    assert state.data["quick_links"] == []

    # The plain mode skips color selection and keeps its mode in the confirmation keyboard.
    await studio.quick_buttons_start(
        FakeCallback(f"studio:quick:start:plain:{draft.id}"), owner, service, state
    )
    plain_message = FakeMessage("https://example.org")
    plain_message.caption = None
    plain_message.entities = []
    plain_message.caption_entities = []
    await studio.receive_quick_links(plain_message, state)
    plain_labels = FakeMessage("بازدید سایت")
    await studio.receive_quick_labels(plain_labels, state)
    assert "چند دکمه" in plain_labels.responses[-1][0]

    plain_layout = FakeCallback(f"studio:quick:layout:1:{draft.id}")
    await studio.quick_buttons_layout(plain_layout, state)
    confirm_markup = plain_layout.message.edits[-1][1]["reply_markup"]
    assert any(
        button.callback_data == f"studio:quick:start:plain:{draft.id}"
        for row in confirm_markup.inline_keyboard
        for button in row
    )

    await studio.quick_buttons_confirm(
        FakeCallback(f"studio:quick:confirm:{draft.id}"), owner, service, state
    )
    saved = await service.get_draft(owner, draft.id)
    assert saved is not None
    assert len(saved.buttons) == 1
    assert saved.buttons[0][0].color.value == "none"


@pytest.mark.asyncio
async def test_quick_link_wizard_rejects_expired_and_invalid_inputs(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    state = FakeState()

    expired_message = FakeMessage("https://example.com")
    await studio.receive_quick_links(expired_message, state)
    assert await state.get_state() is None
    assert "منقضی" in expired_message.responses[0][0]

    draft = await service.create_draft(owner, title="Quick links validation")
    await state.update_data(draft_id=draft.id, quick_links=[], quick_mode="colored")
    invalid_links = FakeMessage("no link here")
    invalid_links.caption = None
    invalid_links.entities = []
    invalid_links.caption_entities = []
    await studio.receive_quick_links(invalid_links, state)
    assert "لینکی پیدا نکردم" in invalid_links.responses[0][0]

    too_many = FakeMessage(" ".join(f"https://example{i}.com" for i in range(21)))
    too_many.caption = None
    too_many.entities = []
    too_many.caption_entities = []
    await studio.receive_quick_links(too_many, state)
    assert "حداکثر ۲۰" in too_many.responses[0][0]

    invalid_color = FakeCallback(f"studio:quick:color:purple:{draft.id}")
    await studio.quick_buttons_color(invalid_color, state)
    assert invalid_color.answers[0][1]["show_alert"] is True

    stale_layout = FakeCallback(f"studio:quick:layout:2:{draft.id}")
    await studio.quick_buttons_layout(stale_layout, state)
    assert stale_layout.answers[0][1]["show_alert"] is True

    stale_confirm = FakeCallback(f"studio:quick:confirm:{draft.id}")
    await studio.quick_buttons_confirm(stale_confirm, owner, service, state)
    assert stale_confirm.answers[0][1]["show_alert"] is True


@pytest.mark.asyncio
async def test_publish_continues_when_callback_acknowledgement_fails(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio_service = MessageStudioService(database.sessions)
    dest_service = DestinationService(database.sessions)
    pub_service = PublishingService(database.sessions)
    state = FakeState()

    draft = await studio_service.create_draft(owner, title="Callback failure")
    draft = await studio_service.set_text(owner, draft.id, "hello")
    dest = await dest_service.add_chat(FakeVerifyBot(), added_by_user_id=owner.id, chat_id=-987654)
    token = "1234567890abcdef"
    await state.update_data(
        draft_id=draft.id,
        selected_destinations=[dest.id],
        publish_batch_token=token,
    )
    await state.set_state(MessageStudioStates.selecting_destinations)

    callback = FakeCallback(
        f"studio:publish_exec:{draft.id}:{token}",
        bot=FakeVerifyBot(),
        answer_error=FakeTelegramAPIError("query is too old"),
    )
    await studio.publish_execute_callback(
        callback, owner, studio_service, dest_service, pub_service, state
    )

    assert callback.message.edits
    assert "موفقیت کامل" in callback.message.edits[0][0]
    assert await state.get_state() == MessageStudioStates.editing_hub.state


@pytest.mark.asyncio
async def test_studio_fsm_sequential_media_and_fallback_keep_state(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    state = FakeState()

    await studio.create_draft_callback(FakeCallback("studio:new:none"), owner, service, state)
    draft_id = state.data["draft_id"]

    await studio.prompt_text_callback(
        FakeCallback(f"studio:edit_text:{draft_id}"), owner, service, state
    )
    assert await state.get_state() == MessageStudioStates.waiting_text.state

    non_text = FakeMessage(photo=[SimpleNamespace(file_id="x", file_unique_id="u")])
    await studio.invalid_text_input_fallback(non_text, state)
    assert await state.get_state() == MessageStudioStates.waiting_text.state
    assert "به‌صورت متن" in non_text.responses[0][0]

    await studio.receive_text_handler(FakeMessage("<b>متن معتبر</b>"), owner, service, state)
    assert await state.get_state() == MessageStudioStates.editing_hub.state

    # Media items are added individually one update at a time (not buffered via media_group_id).
    await studio.prompt_media_callback(
        FakeCallback(f"studio:media_input:{draft_id}"), owner, service, state
    )
    bad_media = FakeMessage(text="not-a-media")
    await studio.invalid_media_input_fallback(bad_media, state)
    assert await state.get_state() == MessageStudioStates.waiting_media.state
    assert "عکس، ویدئو یا فایل" in bad_media.responses[0][0]

    await studio.receive_media_handler(
        FakeMessage(photo=[SimpleNamespace(file_id="p1", file_unique_id="u1")]),
        owner,
        service,
        state,
    )
    await studio.receive_media_handler(
        FakeMessage(photo=[SimpleNamespace(file_id="p2", file_unique_id="u2")]),
        owner,
        service,
        state,
    )
    assert await state.get_state() == MessageStudioStates.waiting_media.state
    saved = await service.get_draft(owner, draft_id)
    assert saved is not None and len(saved.media) == 2


@pytest.mark.asyncio
async def test_publish_callbacks_reject_forged_stale_and_cross_admin_requests(database):
    users = UserService(database.sessions, owner_telegram_id=101)
    owner = await users.ensure_owner()
    await users.add_admin(202, added_by_user_id=owner.id)
    admin = await users.get_identity(202)
    assert admin is not None

    dest_svc = DestinationService(database.sessions)
    dest = await dest_svc.add_chat(FakeVerifyBot(), added_by_user_id=owner.id, chat_id=-1001)
    studio_svc = MessageStudioService(database.sessions)
    pub_svc = PublishingService(database.sessions)

    draft = await studio_svc.create_draft(owner)
    await studio_svc.set_text(owner, draft.id, "<b>تست انتشار</b>")
    state = FakeState()

    cb_wrong_state = FakeCallback(f"studio:toggle_dest:{draft.id}:{dest.id}:0000000000000000")
    await studio.toggle_destination_selection_callback(
        cb_wrong_state, owner, studio_svc, dest_svc, state
    )
    assert cb_wrong_state.answers[0][1]["show_alert"] is True

    await studio.publish_menu_callback(
        FakeCallback(f"studio:publish_menu:{draft.id}"),
        owner,
        studio_svc,
        dest_svc,
        pub_svc,
        state,
    )
    assert await state.get_state() == MessageStudioStates.selecting_destinations.state
    token = state.data["publish_batch_token"]

    cb_unknown_dest = FakeCallback(f"studio:toggle_dest:{draft.id}:99999:{token}")
    await studio.toggle_destination_selection_callback(
        cb_unknown_dest, owner, studio_svc, dest_svc, state
    )
    assert cb_unknown_dest.answers[0][1]["show_alert"] is True

    cb_stale_toggle = FakeCallback(f"studio:toggle_dest:{draft.id}:{dest.id}:{'0' * 16}")
    await studio.toggle_destination_selection_callback(
        cb_stale_toggle, owner, studio_svc, dest_svc, state
    )
    assert cb_stale_toggle.answers[0][1]["show_alert"] is True
    assert state.data["selected_destinations"] == []

    await studio.toggle_destination_selection_callback(
        FakeCallback(f"studio:toggle_dest:{draft.id}:{dest.id}:{token}"),
        owner,
        studio_svc,
        dest_svc,
        state,
    )
    assert state.data["selected_destinations"] == [dest.id]

    cb_bad_token = FakeCallback(
        f"studio:publish_exec:{draft.id}:0000000000000000", bot=FakeVerifyBot()
    )
    await studio.publish_execute_callback(cb_bad_token, owner, studio_svc, dest_svc, pub_svc, state)
    assert cb_bad_token.answers[0][1]["show_alert"] is True

    cb_wrong_actor = FakeCallback(f"studio:publish_exec:{draft.id}:{token}", bot=FakeVerifyBot())
    await studio.publish_execute_callback(
        cb_wrong_actor, admin, studio_svc, dest_svc, pub_svc, state
    )
    assert cb_wrong_actor.answers[0][1]["show_alert"] is True

    cb_exec = FakeCallback(f"studio:publish_exec:{draft.id}:{token}", bot=FakeVerifyBot())
    await studio.publish_execute_callback(cb_exec, owner, studio_svc, dest_svc, pub_svc, state)
    assert await state.get_state() == MessageStudioStates.editing_hub.state
    assert "موفقیت کامل" in cb_exec.message.edits[0][0]

    cb_replay = FakeCallback(f"studio:publish_exec:{draft.id}:{token}", bot=FakeVerifyBot())
    await studio.publish_execute_callback(cb_replay, owner, studio_svc, dest_svc, pub_svc, state)
    assert cb_replay.answers[0][1]["show_alert"] is True


@pytest.mark.asyncio
async def test_legacy_two_arg_start_and_home_signatures_still_work():
    owner = UserIdentity(
        id=1,
        telegram_user_id=101,
        role=UserRole.OWNER,
        username="owner",
        first_name="Owner",
        last_name=None,
    )
    msg = FakeMessage()
    await start.start_handler(msg, owner)
    assert "Glassi Bot" in msg.responses[0][0]

    cb = FakeCallback("menu:home", message=FakeMessage())
    await start.home_callback(cb, owner)
    assert "Glassi Bot" in cb.message.edits[0][0]

    state = FakeState()
    await state.set_state(MessageStudioStates.selecting_destinations)
    cancel_msg = FakeMessage("/cancel")
    await start.cancel_handler(cancel_msg, owner, state)
    assert await state.get_state() is None


@pytest.mark.asyncio
async def test_studio_draft_text_buttons_and_archive_handler_flow(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    state = FakeState()

    entry = FakeMessage()
    await studio.studio_command(entry, owner, service, state)
    assert entry.responses and "استودیو" in entry.responses[0][0]

    await studio.create_draft_callback(FakeCallback("studio:new:none"), owner, service, state)
    draft_id = state.data["draft_id"]

    await studio.prompt_rename_callback(
        FakeCallback(f"studio:rename:{draft_id}"), owner, service, state
    )
    await studio.receive_title_handler(FakeMessage("پیام آزمایشی"), owner, service, state)
    renamed = await service.get_draft(owner, draft_id)
    assert renamed is not None and renamed.title == "پیام آزمایشی"

    await studio.prompt_text_callback(
        FakeCallback(f"studio:edit_text:{draft_id}"), owner, service, state
    )
    invalid = FakeMessage("<script>blocked</script>")
    await studio.receive_text_handler(invalid, owner, service, state)
    assert invalid.responses and "مجاز نیست" in invalid.responses[0][0]
    assert await state.get_state() == MessageStudioStates.waiting_text.state

    await studio.receive_text_handler(FakeMessage("<b>متن معتبر</b>"), owner, service, state)
    await studio.manage_buttons_callback(FakeCallback(f"studio:buttons:{draft_id}"), owner, service)
    await studio.prompt_buttons_callback(
        FakeCallback(f"studio:buttons_input:{draft_id}"), owner, service, state
    )
    await studio.receive_buttons_handler(
        FakeMessage("وب‌سایت | url | https://example.com\nکانال | channel | @mychannel"),
        owner,
        service,
        state,
    )
    current = await service.get_draft(owner, draft_id)
    assert current is not None and len(current.buttons) == 2

    await studio.move_button_row_callback(
        FakeCallback(f"studio:btn_mv:{draft_id}:1:-1"), owner, service
    )
    await studio.delete_button_row_callback(
        FakeCallback(f"studio:btn_del:{draft_id}:0"), owner, service
    )
    await studio.clear_buttons_callback(
        FakeCallback(f"studio:btn_clear:{draft_id}"), owner, service
    )
    current = await service.get_draft(owner, draft_id)
    assert current is not None and current.buttons == []

    await studio.toggle_silent_callback(
        FakeCallback(f"studio:opt:silent:{draft_id}"), owner, service, state
    )
    current = await service.get_draft(owner, draft_id)
    assert current is not None and current.disable_notification is True

    await studio.archive_draft_callback(
        FakeCallback(f"studio:archive:{draft_id}"), owner, service, state
    )
    assert await service.get_draft(owner, draft_id) is None


@pytest.mark.asyncio
async def test_studio_media_template_and_preview_handler_flows(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    state = FakeState()

    draft = await service.create_draft(owner, title="قالب اولیه")
    await service.set_text(owner, draft.id, "<b>متن قالب</b>")

    await studio.manage_media_callback(FakeCallback(f"studio:media:{draft.id}"), owner, service)
    await studio.prompt_media_callback(
        FakeCallback(f"studio:media_input:{draft.id}"), owner, service, state
    )
    photo = FakeMessage(photo=[SimpleNamespace(file_id="photo-1", file_unique_id="unique-1")])
    await studio.receive_media_handler(photo, owner, service, state)
    assert "رسانه ثبت شد" in photo.responses[0][0]

    video = FakeMessage()
    video.video = SimpleNamespace(file_id="video-1", file_unique_id="unique-video-1")
    await studio.receive_media_handler(video, owner, service, state)
    saved_media = await service.get_draft(owner, draft.id)
    assert saved_media is not None and len(saved_media.media) == 2

    await studio.clear_media_callback(
        FakeCallback(f"studio:media_clear:{draft.id}"), owner, service
    )
    cleared = await service.get_draft(owner, draft.id)
    assert cleared is not None and cleared.media == []

    await studio.prompt_save_template_callback(
        FakeCallback(f"studio:tpl_save:{draft.id}"), owner, service, state
    )
    await studio.receive_save_template_title_handler(
        FakeMessage("قالب شخصی"), owner, service, state
    )
    templates = await service.list_templates(owner)
    assert len(templates) == 1
    template_id = templates[0].id

    await studio.list_templates_callback(FakeCallback("studio:tpl_list:0"), owner, service)
    await studio.open_template_callback(
        FakeCallback(f"studio:tpl_open:{template_id}"), owner, service, state
    )
    await studio.prompt_template_rename_callback(
        FakeCallback(f"studio:tpl_rename:{template_id}"), owner, service, state
    )
    await studio.receive_template_title_handler(
        FakeMessage("قالب تغییرنام‌یافته"), owner, service, state
    )
    await studio.prompt_template_text_callback(
        FakeCallback(f"studio:tpl_edit_text:{template_id}"), owner, service, state
    )
    await studio.receive_template_text_handler(
        FakeMessage("<b>متن ویرایش‌شده</b>"), owner, service, state
    )
    await studio.prompt_template_buttons_callback(
        FakeCallback(f"studio:tpl_edit_btns:{template_id}"), owner, service, state
    )
    await studio.receive_template_buttons_handler(
        FakeMessage("وب‌سایت | url | https://example.org"), owner, service, state
    )

    target = await service.create_draft(owner, title="مقصد قالب")
    await studio.apply_template_callback(
        FakeCallback(f"studio:tpl_apply:{target.id}:{template_id}"),
        owner,
        service,
        state,
    )
    applied = await service.get_draft(owner, target.id)
    assert applied is not None
    assert applied.text_html == "<b>متن ویرایش‌شده</b>"
    assert len(applied.buttons) == 1

    preview_callback = FakeCallback(f"studio:preview:{target.id}", bot=FakeVerifyBot())
    await studio.preview_callback(preview_callback, owner, service, publishing, state)
    assert any("پیش‌نمایش" in str(answer[0]) for answer in preview_callback.answers)

    await studio.delete_template_callback(
        FakeCallback(f"studio:tpl_del:{template_id}"), owner, service, state
    )
    assert await service.get_template(owner, template_id) is None


@pytest.mark.asyncio
async def test_message_editor_groups_content_and_advanced_options(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = MessageStudioService(database.sessions)
    draft = await service.create_draft(owner, title="Guided editor")

    content_callback = FakeCallback(f"studio:content:{draft.id}")
    await studio.open_content_menu_callback(content_callback, owner, service)
    content_markup = content_callback.message.edits[-1][1]["reply_markup"]
    content_callbacks = {
        button.callback_data for row in content_markup.inline_keyboard for button in row
    }
    assert f"studio:edit_text:{draft.id}" in content_callbacks
    assert f"studio:media:{draft.id}" in content_callbacks
    assert f"studio:buttons:{draft.id}" in content_callbacks

    options_callback = FakeCallback(f"studio:options:{draft.id}")
    await studio.open_options_menu_callback(options_callback, owner, service)
    options_markup = options_callback.message.edits[-1][1]["reply_markup"]
    options_callbacks = {
        button.callback_data for row in options_markup.inline_keyboard for button in row
    }
    assert f"studio:rename:{draft.id}" in options_callbacks
    assert f"studio:tpl_save:{draft.id}" in options_callbacks
    assert f"studio:archive:{draft.id}" in options_callbacks



def test_schedule_delay_parser_supports_persian_units_and_limits():
    assert studio._parse_schedule_delay("۲ روز ۳ ساعت ۲۰ دقیقه") == (
        2 * 86400 + 3 * 3600 + 20 * 60
    )
    assert studio._parse_schedule_delay("۲ روز و ۳ ساعت") == 2 * 86400 + 3 * 3600
    assert studio._parse_schedule_delay("۱ ماه") == 30 * 86400
    assert studio._parse_schedule_delay("45 ثانیه") == 45
    assert studio._parse_schedule_delay("فردا") is None
    assert studio._parse_schedule_delay("۰ ثانیه") is None
    assert studio._parse_schedule_delay("۱۳ ماه") is None
