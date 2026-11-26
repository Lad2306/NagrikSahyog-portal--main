from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

engine = None


class _SessionMaker:
    factory = None

    def __call__(self, *args, **kwargs):
        if self.factory is None:
            raise RuntimeError("Database is not initialised yet.")
        return self.factory(*args, **kwargs)


SessionLocal = _SessionMaker()


class Base(DeclarativeBase):
    pass


def init_engine(database_url: str):
    global engine
    engine = create_async_engine(database_url, echo=False, future=True)
    SessionLocal.factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine


async def create_tables():
    from sqlalchemy import text

    from app import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_funding_issue ON fundings(issue_id)"))
    except Exception:
        pass
