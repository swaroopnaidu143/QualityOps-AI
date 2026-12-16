"""Interactive, idempotent first administrator bootstrap."""

import getpass

from sqlalchemy import func, select, text

from backend.app.auth.passwords import hash_password
from backend.app.db.session import SessionLocal
from backend.app.models.user import User, UserRole


def main():
    with SessionLocal() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(814728310)"))
        if db.scalar(
            select(func.count()).select_from(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
        ):
            print("An active administrator already exists; no changes made.")
            return
        email = input("Administrator email: ").strip().casefold()
        name = input("Administrator full name: ").strip()
        password = getpass.getpass("Administrator password (12+ characters): ")
        confirm = getpass.getpass("Confirm password: ")
        if not email or not name or len(password) < 12 or password != confirm:
            raise SystemExit("Valid identity and matching password of at least 12 characters are required.")
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            raise SystemExit("Account already exists; no password or role was changed.")
        db.add(
            User(
                email=email,
                full_name=name,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
            )
        )
        db.commit()
        print("Administrator created.")


if __name__ == "__main__":
    main()
