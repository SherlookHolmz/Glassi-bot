import pytest

from app.db.models import UserRole
from app.services.users import OwnerConfigurationError, UserService


@pytest.mark.asyncio
async def test_owner_bootstrap_is_idempotent(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    first = await service.ensure_owner()
    second = await service.ensure_owner()
    assert first.id == second.id
    assert first.telegram_user_id == 101
    assert first.role == UserRole.OWNER
    assert await service.get_identity(101) == second


@pytest.mark.asyncio
async def test_owner_admin_grant_and_soft_revocation(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    owner = await service.ensure_owner()
    assert await service.add_admin(202, added_by_user_id=owner.id) is True
    assert await service.add_admin(202, added_by_user_id=owner.id) is False
    admin = await service.get_identity(202)
    assert admin is not None and admin.role == UserRole.ADMIN
    assert [item.telegram_user_id for item in await service.list_admins()] == [202]
    assert await service.remove_admin(202) is True
    assert await service.remove_admin(202) is False
    assert await service.get_identity(202) is None
    assert await service.list_admins() == []


@pytest.mark.asyncio
async def test_owner_cannot_be_added_or_removed_as_admin(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    owner = await service.ensure_owner()
    with pytest.raises(ValueError, match="cannot be added"):
        await service.add_admin(101, added_by_user_id=owner.id)
    with pytest.raises(ValueError, match="cannot be removed"):
        await service.remove_admin(101)
    assert (await service.get_identity(101)).role == UserRole.OWNER


@pytest.mark.asyncio
async def test_owner_id_mismatch_fails_closed(database):
    await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    replacement = UserService(database.sessions, owner_telegram_id=202)
    with pytest.raises(OwnerConfigurationError, match="conflicts"):
        await replacement.ensure_owner()


@pytest.mark.asyncio
async def test_inactive_admin_can_be_reactivated_without_duplicate_row(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    owner = await service.ensure_owner()
    await service.add_admin(202, added_by_user_id=owner.id)
    await service.remove_admin(202)
    assert await service.add_admin(202, added_by_user_id=owner.id) is True
    admins = await service.list_admins()
    assert len(admins) == 1 and admins[0].telegram_user_id == 202
