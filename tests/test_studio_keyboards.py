from types import SimpleNamespace

from app.bot.keyboards.studio import (
    buttons_manager_keyboard,
    cancel_step_keyboard,
    cancel_template_step_keyboard,
    destination_picker_keyboard,
    draft_editor_keyboard,
    draft_content_keyboard,
    draft_options_keyboard,
    media_manager_keyboard,
    studio_entry_keyboard,
    template_detail_keyboard,
    templates_list_keyboard,
)


def _callbacks(markup):
    return [button.callback_data for row in markup.inline_keyboard for button in row]


def test_studio_entry_keyboard_handles_recent_published_and_corrupt_drafts():
    drafts = [
        SimpleNamespace(
            id=1,
            title="published",
            status=SimpleNamespace(value="published"),
            is_corrupt=False,
        ),
        SimpleNamespace(
            id=2,
            title="broken",
            status=SimpleNamespace(value="draft"),
            is_corrupt=True,
        ),
        *[
            SimpleNamespace(
                id=index,
                title=f"draft-{index}",
                status=SimpleNamespace(value="draft"),
                is_corrupt=False,
            )
            for index in range(3, 9)
        ],
    ]
    callbacks = _callbacks(studio_entry_keyboard(drafts))
    assert "studio:open:1" in callbacks
    assert "studio:archive:2" in callbacks
    assert "studio:open:5" in callbacks
    assert "studio:open:7" not in callbacks


def test_draft_editor_keyboard_and_button_manager_cover_empty_and_multirow_states():
    draft = SimpleNamespace(
        id=12,
        disable_notification=True,
        buttons=[
            [SimpleNamespace(text="First")],
            [SimpleNamespace(text="Second")],
        ],
    )
    callbacks = _callbacks(draft_editor_keyboard(draft))
    assert "studio:content:12" in callbacks
    assert "studio:options:12" in callbacks
    assert "studio:publish_menu:12" in callbacks

    content_callbacks = _callbacks(draft_content_keyboard(12))
    assert "studio:edit_text:12" in content_callbacks
    assert "studio:media:12" in content_callbacks
    assert "studio:buttons:12" in content_callbacks

    options_callbacks = _callbacks(draft_options_keyboard(draft))
    assert "studio:opt:silent:12" in options_callbacks
    assert "studio:rename:12" in options_callbacks
    assert "studio:tpl_save:12" in options_callbacks
    assert "studio:archive:12" in options_callbacks

    manager = _callbacks(buttons_manager_keyboard(draft))
    assert "studio:btn_del:12:0" in manager
    assert "studio:btn_mv:12:0:1" in manager
    assert "studio:btn_mv:12:1:-1" in manager
    assert "studio:btn_clear:12" in manager

    draft.disable_notification = False
    draft.buttons = []
    callbacks = _callbacks(draft_editor_keyboard(draft))
    assert "studio:options:12" in callbacks
    assert "studio:btn_clear:12" not in _callbacks(buttons_manager_keyboard(draft))


def test_media_manager_and_destination_picker_hide_inactive_targets():
    draft = SimpleNamespace(id=5, media=[SimpleNamespace(file_id="photo")])
    media_callbacks = _callbacks(media_manager_keyboard(draft))
    assert "studio:media_input:5" in media_callbacks
    assert "studio:media_clear:5" in media_callbacks
    assert "studio:media_clear:5" not in _callbacks(
        media_manager_keyboard(SimpleNamespace(id=5, media=[]))
    )

    destinations = [
        SimpleNamespace(id=1, title="Active Channel", is_active=True),
        SimpleNamespace(id=2, title="Disabled Channel", is_active=False),
    ]
    unselected = _callbacks(destination_picker_keyboard(5, destinations, set(), "a" * 16))
    selected = _callbacks(destination_picker_keyboard(5, destinations, {1}, "a" * 16))
    assert "studio:toggle_dest:5:1:" + "a" * 16 in unselected
    assert not any("toggle_dest:5:2:" in item for item in unselected)
    assert "studio:publish_exec:5:" + "a" * 16 in selected


def test_template_keyboards_cover_normal_corrupt_and_apply_modes():
    templates = [
        SimpleNamespace(id=1, title="normal", is_corrupt=False),
        SimpleNamespace(id=2, title="broken", is_corrupt=True),
    ]
    regular = _callbacks(templates_list_keyboard(templates))
    apply_mode = _callbacks(templates_list_keyboard(templates, apply_draft_id=7))
    assert "studio:tpl_open:1" in regular
    assert "studio:tpl_del:2" in regular
    assert "studio:tpl_apply:7:1" in apply_mode
    assert "studio:open:7" in apply_mode
    assert "menu:studio" in regular

    detail = _callbacks(template_detail_keyboard(1))
    assert "studio:tpl_rename:1" in detail
    assert "studio:tpl_edit_text:1" in detail
    assert "studio:tpl_edit_btns:1" in detail
    assert "studio:tpl_del:1" in detail
    assert "studio:tpl_list:0" in detail


def test_cancel_keyboards_return_to_correct_editor():
    assert _callbacks(cancel_step_keyboard(3)) == ["studio:open:3"]
    assert _callbacks(cancel_template_step_keyboard(9)) == ["studio:tpl_open:9"]
