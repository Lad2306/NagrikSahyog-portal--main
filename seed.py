"""Create the four demo logins. Does not insert problems, ideas, or fundings."""

import asyncio

from sqlalchemy import delete, select

from app import create_app
from app.auth_utils import hash_password
from app.database import SessionLocal, create_tables
from app.models import Funding, Idea, Issue, Notification, ProjectUpdate, User


async def clear_civic():
    async with SessionLocal() as session:
        await session.execute(delete(Notification))
        await session.execute(delete(ProjectUpdate))
        await session.execute(delete(Funding))
        await session.execute(delete(Idea))
        await session.execute(delete(Issue))
        await session.commit()


async def seed():
    create_app()
    await create_tables()
    await clear_civic()
    async with SessionLocal() as session:
        accounts = [
            ("citizen", "Citizen@123", "citizen", None),
            ("university", "University@123", "university", None),
            ("funder", "Funder@123", "funder", None),
            ("government", "Government@123", "government", None),
        ]
        for username, password, role, org in accounts:
            found = (
                await session.execute(select(User).where(User.username == username))
            ).scalar_one_or_none()
            if found:
                found.organization = org
                found.district = None
                found.state = None
                continue
            session.add(
                User(
                    username=username,
                    password_hash=hash_password(password),
                    email=None,
                    phone=None,
                    role=role,
                    organization=org,
                    district=None,
                    state=None,
                    avatar_color="#FF5A3D",
                )
            )
        await session.commit()
        print("Accounts ready. Civic data cleared.")
        print("citizen / Citizen@123")
        print("university / University@123")
        print("funder / Funder@123")
        print("government / Government@123")


if __name__ == "__main__":
    asyncio.run(seed())
