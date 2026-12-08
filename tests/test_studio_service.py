import pytest
from sqlalchemy import select

from app.bot.keyboards.studio import studio_entry_keyboard, templates_list_keyboard
from app.db.models import UserAccount
from app.db.models.message_draft import ContentType, MessageDraft, MessageTemplate, TemplateKind
from app.services.studio import MAX_TEMPLATES_PER_ACTOR, MessageStudioService
from app.services.studio_validation import MediaItemSpec, ValidationError
from app.services.users import UserService


@pytest.fixture
async def studio_actors(database):
    users = UserService(database.sessions, owner_telegram_id=101)
    owner = await users.ensure_owner()
    await users.add_admin(202, added_by_user_id=owner.id)
    await users.add_admin(303, added_by_user_id=owner.id)
    admin_a = await users.get_identity(202)
    admin_b = await users.get_identity(303)
    assert admin_a is not None and admin_b is not None
    return MessageStudioService(database.sessions), owner, admin_a, admin_b


@pytest.mark.asyncio
async def test_corrupt_draft_and_template_rows_do_not_break_lists_and_can_be_cleaned(
    database, studio_actors
):
    service, owner, _admin_a, _admin_b = studio_actors
    good_draft = await service.create_draft(owner, title="داده سالم")
    bad_draft = await service.create_draft(owner, title="داده خراب")
    await service.set_text(owner, good_draft.id, "متن سالم")
    template = await service.create_template_from_draft(owner, good_draft.id, title="قالب سالم")

    async with database.sessions.begin() as session:
        bad_draft_row = await session.get(MessageDraft, bad_draft.id)
        template_row = await session.get(MessageTemplate, template.id)
        assert bad_draft_row is not None and template_row is not None
        bad_draft_row.buttons_json = {"not": "a list"}
        template_row.buttons_json = {"not": "a list"}

    drafts = await service.list_drafts(owner)
    assert {item.id for item in drafts} == {good_draft.id, bad_draft.id}
    corrupt_draft = next(item for item in drafts if item.id == bad_draft.id)
    assert corrupt_draft.is_corrupt is True
    draft_keyboard = studio_entry_keyboard([corrupt_draft])
    assert any(
        button.callback_data == f"studio:archive:{bad_draft.id}"
        for row in draft_keyboard.inline_keyboard
        for button in row
    )
    assert await service.get_draft(owner, bad_draft.id) is None

    templates = await service.list_templates(owner)
    assert len(templates) == 1
    assert templates[0].id == template.id
    assert templates[0].is_corrupt is True
    template_keyboard = templates_list_keyboard(templates)
    assert template_keyboard.inline_keyboard[0][0].callback_data == f"studio:tpl_del:{template.id}"
    assert await service.get_template(owner, template.id) is None

    assert await service.archive_draft(owner, bad_draft.id) is True
    assert await service.delete_template(owner, template.id) is True
    assert all(item.id != bad_draft.id for item in await service.list_drafts(owner))
    assert await service.list_templates(owner) == []


@pytest.mark.asyncio
async def test_draft_ownership_isolation_and_owner_override(studio_actors):
    service, owner, admin_a, admin_b = studio_actors
    draft_a = await service.create_draft(admin_a, title="پیش‌نویس الف")
    await service.set_text(admin_a, draft_a.id, "<b>متن الف</b>")

    assert await service.get_draft(admin_b, draft_a.id) is None
    assert await service.list_drafts(admin_b) == []
    assert await service.archive_draft(admin_b, draft_a.id) is False
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await service.rename_draft(admin_b, draft_a.id, "تغییر غیرمجاز")
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await service.set_text(admin_b, draft_a.id, "هک")
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await service.set_buttons_from_text(admin_b, draft_a.id, "x | https://example.com")
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await service.toggle_silent(admin_b, draft_a.id)

    assert await service.get_draft(admin_a, draft_a.id) is not None
    owner_view = await service.get_draft(owner, draft_a.id)
    assert owner_view is not None and owner_view.title == "پیش‌نویس الف"
    assert len(await service.list_drafts(owner)) == 1


@pytest.mark.asyncio
async def test_personal_template_crud_ownership_and_snapshot_isolation(studio_actors):
    service, owner, admin_a, admin_b = studio_actors
    draft = await service.create_draft(admin_a, template_kind=TemplateKind.AD)
    await service.set_text(admin_a, draft.id, "<b>متن قالب</b>")
    tpl = await service.create_template_from_draft(admin_a, draft.id, title="قالب شخصی الف")

    assert await service.get_template(admin_b, tpl.id) is None
    assert await service.list_templates(admin_b) == []
    assert await service.delete_template(admin_b, tpl.id) is False
    draft_b = await service.create_draft(admin_b)
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await service.apply_template_to_draft(admin_b, draft_b.id, tpl.id)

    updated_tpl = await service.update_template(
        admin_a,
        tpl.id,
        title="قالب ویرایش‌شده",
        raw_html="<i>متن جدید</i>",
        raw_buttons_text="دکمه | url | https://example.com | سبز",
    )
    assert updated_tpl.title == "قالب ویرایش‌شده"

    target = await service.create_draft(admin_a)
    applied = await service.apply_template_to_draft(admin_a, target.id, tpl.id)
    assert applied.text_html == "<i>متن جدید</i>"
    assert len(applied.buttons) == 1

    assert len(await service.list_templates(owner)) == 1
    assert await service.delete_template(admin_a, tpl.id) is True
    persisted_target = await service.get_draft(admin_a, target.id)
    assert persisted_target is not None and persisted_target.text_html == "<i>متن جدید</i>"


@pytest.mark.asyncio
async def test_personal_template_preserves_generated_media(studio_actors):
    service, _owner, admin_a, _admin_b = studio_actors
    source = await service.create_draft(admin_a, title="قالب تصویری")
    await service.set_text(admin_a, source.id, "کپشن تصویر")
    await service.add_media_item(admin_a, source.id, MediaItemSpec("photo", "generated-photo-id"))

    template = await service.create_template_from_draft(admin_a, source.id)
    assert len(template.media) == 1
    assert template.media[0].file_id == "generated-photo-id"

    target = await service.create_draft(admin_a, title="پیش‌نویس مقصد")
    applied = await service.apply_template_to_draft(admin_a, target.id, template.id)
    assert applied.content_type == ContentType.PHOTO
    assert applied.text_html == "کپشن تصویر"
    assert [item.file_id for item in applied.media] == ["generated-photo-id"]


@pytest.mark.asyncio
async def test_deactivated_actor_with_stale_identity_is_denied_everywhere(database, studio_actors):
    service, stale_owner, stale_admin_a, _admin_b = studio_actors

    # Create drafts & templates while accounts are active.
    admin_draft = await service.create_draft(stale_admin_a, title="پیش‌نویس ادمین")
    await service.set_text(stale_admin_a, admin_draft.id, "<b>متن</b>")
    admin_tpl = await service.create_template_from_draft(
        stale_admin_a, admin_draft.id, title="قالب ادمین"
    )
    owner_draft = await service.create_draft(stale_owner, title="پیش‌نویس مالک")
    await service.set_text(stale_owner, owner_draft.id, "<b>متن مالک</b>")
    owner_tpl = await service.create_template_from_draft(
        stale_owner, owner_draft.id, title="قالب مالک"
    )

    # Deactivate Admin A in DB and verify stale UserIdentity is blocked on every query.
    async with database.sessions.begin() as session:
        row = await session.scalar(select(UserAccount).where(UserAccount.id == stale_admin_a.id))
        assert row is not None
        row.is_active = False

    with pytest.raises(ValidationError):
        await service.create_draft(stale_admin_a)
    assert await service.get_draft(stale_admin_a, admin_draft.id) is None
    assert await service.list_drafts(stale_admin_a) == []
    with pytest.raises(ValidationError):
        await service.rename_draft(stale_admin_a, admin_draft.id, "عنوان جدید")
    with pytest.raises(ValidationError):
        await service.set_text(stale_admin_a, admin_draft.id, "متن جدید")
    assert await service.archive_draft(stale_admin_a, admin_draft.id) is False
    with pytest.raises(ValidationError):
        await service.create_template_from_draft(stale_admin_a, admin_draft.id, title="تازه")
    assert await service.list_templates(stale_admin_a) == []
    assert await service.get_template(stale_admin_a, admin_tpl.id) is None
    with pytest.raises(ValidationError):
        await service.update_template(stale_admin_a, admin_tpl.id, title="تغییر")
    assert await service.delete_template(stale_admin_a, admin_tpl.id) is False
    with pytest.raises(ValidationError):
        await service.apply_template_to_draft(stale_admin_a, admin_draft.id, admin_tpl.id)

    # Deactivate Owner in DB and verify stale Owner identity is also blocked.
    async with database.sessions.begin() as session:
        owner_row = await session.scalar(
            select(UserAccount).where(UserAccount.id == stale_owner.id)
        )
        assert owner_row is not None
        owner_row.is_active = False

    with pytest.raises(ValidationError):
        await service.create_draft(stale_owner)
    assert await service.get_draft(stale_owner, owner_draft.id) is None
    assert await service.list_drafts(stale_owner) == []
    assert await service.list_templates(stale_owner) == []
    assert await service.get_template(stale_owner, owner_tpl.id) is None
    with pytest.raises(ValidationError):
        await service.apply_template_to_draft(stale_owner, owner_draft.id, owner_tpl.id)


@pytest.mark.asyncio
async def test_template_limit_per_actor_enforced(studio_actors):
    service, _owner, admin_a, _admin_b = studio_actors
    draft = await service.create_draft(admin_a)
    await service.set_text(admin_a, draft.id, "متن نمونه")
    for idx in range(MAX_TEMPLATES_PER_ACTOR):
        await service.create_template_from_draft(admin_a, draft.id, title=f"قالب {idx}")
    with pytest.raises(ValidationError, match="سقف"):
        await service.create_template_from_draft(admin_a, draft.id, title="اضافی")


@pytest.mark.asyncio
async def test_media_album_and_button_invariants(studio_actors):
    service, _owner, admin_a, _admin_b = studio_actors
    draft = await service.create_draft(admin_a)
    with pytest.raises(ValidationError, match="خالی"):
        await service.set_text(admin_a, draft.id, "   ")
    await service.set_text(admin_a, draft.id, "کپشن آلبوم")
    await service.add_media_item(admin_a, draft.id, MediaItemSpec("photo", "f1"))
    album = await service.add_media_item(admin_a, draft.id, MediaItemSpec("photo", "f2"))
    assert album.content_type == ContentType.ALBUM

    with pytest.raises(ValidationError, match="آلبوم"):
        await service.set_buttons_from_text(admin_a, draft.id, "لینک | https://example.com")
    with pytest.raises(ValidationError, match="سند"):
        await service.add_media_item(admin_a, draft.id, MediaItemSpec("document", "doc1"))
