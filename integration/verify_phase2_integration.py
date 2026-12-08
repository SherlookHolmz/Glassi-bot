from __future__ import annotations

from pathlib import Path

ROOT = Path.cwd()

REQUIRED: dict[str, tuple[str, ...]] = {
    "app/bot/keyboards/studio.py": (
        'f"studio:toggle_dest:{draft_id}:{dest.id}:{batch_token}"',
    ),
    "app/bot/handlers/studio.py": (
        "callback_token = parts[4] if len(parts) == 5 else \"\"",
        "callback_token != batch_token",
        "type(value) is not int",
        'batch_key=f"p{draft_id}_{batch_token}"',
        "publishing_service.validate_draft_for_publish(draft)",
    ),
    "app/services/publishing.py": (
        "def validate_draft_for_publish(draft: DraftInfo) -> None:",
        "async def recover_interrupted_sends(self) -> int:",
    ),
    "app/main.py": (
        'dispatcher[\n            "publishing_service"\n        ].recover_interrupted_sends()',
        '"Recovered interrupted publish batches: count=%s"',
    ),
    "app/bot/dispatcher.py": (
        'dispatcher["publishing_service"] = publishing_service',
        "studio.router,",
    ),
    "tests/test_publishing_service.py": (
        "class GroupVerifyBot(FakeVerifyBot):",
        '"مجوز ارسال پیام"',
    ),
    "tests/test_studio_handlers.py": (
        "cb_stale_toggle",
        'f"studio:toggle_dest:{draft.id}:{dest.id}:{token}"',
    ),
    "tests/test_main.py": (
        'events.append("publish-recovery")',
        'events.index("publish-recovery") < next(',
    ),
    "tests/test_publish_recovery.py": (
        "PublishAttemptStatus.UNKNOWN.value",
        "PublishAttemptStatus.FAILED.value",
        "recover_interrupted_sends() == 0",
    ),
}


def main() -> None:
    errors: list[str] = []
    for relative, needles in REQUIRED.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing: {relative}")
            continue
        content = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in content:
                errors.append(f"{relative}: expected integration marker not found: {needle!r}")

    model = (ROOT / "app/db/models/message_draft.py").read_text(encoding="utf-8")
    migration = (ROOT / "alembic/versions/0003_message_studio.py").read_text(encoding="utf-8")
    if "pin_message" in model or "pinned" in model:
        errors.append("Pin fields remain in app/db/models/message_draft.py")
    if "pin_message" in migration or "pinned" in migration:
        errors.append("Pin fields remain in migration 0003")

    if errors:
        raise SystemExit("Phase 2 integration verification FAILED:\n- " + "\n- ".join(errors))
    print(f"Phase 2 integration markers verified across {len(REQUIRED)} files; Pin fields absent.")


if __name__ == "__main__":
    main()
