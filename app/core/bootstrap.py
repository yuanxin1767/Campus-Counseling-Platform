from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.security import hash_password
from app.models.entities import UserAccount
from app.services.knowledge import KnowledgeService


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)


def seed_data(db: Session) -> None:
    settings = get_settings()
    if (
        db.query(UserAccount).count() == 0
        and settings.bootstrap_admin_username.strip()
        and settings.bootstrap_admin_password
    ):
        admin = UserAccount(
            username=settings.bootstrap_admin_username.strip(),
            display_name=settings.bootstrap_admin_display_name.strip() or "Administrator",
            password_hash=hash_password(settings.bootstrap_admin_password),
        )
        admin.roles = {"ROLE_ADMIN", "ROLE_USER"}
        db.add(admin)
        db.commit()

    service = KnowledgeService(db, settings)
    if service.count() == 0:
        root = Path(__file__).resolve().parents[1]
        for file in sorted((root / "knowledge").glob("*.md")):
            service.ingest(file.name, file.read_text(encoding="utf-8"))
