from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.models import CorpusState, Document, QueryTrace
from app.models.base import Base


class PostgresService:
    _CORPUS_KEY = "default"

    def __init__(self, dsn: str) -> None:
        self.engine: AsyncEngine = create_async_engine(
            dsn,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        self._session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> AsyncSession:
        return self._session_factory()

    async def create_schema(self) -> None:
        _ = (CorpusState, Document, QueryTrace)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def get_corpus_version(self) -> int:
        async with self.session() as session:
            version = await session.scalar(
                select(CorpusState.version).where(CorpusState.key == self._CORPUS_KEY)
            )
            if version is not None:
                return int(version)

            await self._ensure_corpus_state(session)
            return 1

    async def bump_corpus_version(self) -> int:
        async with self.session() as session:
            await self._ensure_corpus_state(session)
            state = await session.get(CorpusState, self._CORPUS_KEY)
            if state is None:
                raise RuntimeError("Corpus state was not initialized.")

            state.version += 1
            await session.commit()
            await session.refresh(state)
            return state.version

    async def ping(self) -> bool:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True

    async def close(self) -> None:
        await self.engine.dispose()

    async def _ensure_corpus_state(self, session: AsyncSession) -> None:
        statement = (
            insert(CorpusState)
            .values(key=self._CORPUS_KEY, version=1)
            .on_conflict_do_nothing(index_elements=[CorpusState.key])
        )
        await session.execute(statement)
        await session.commit()
