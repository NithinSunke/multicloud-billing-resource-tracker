from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

import oracledb

from app.core.config import settings

oracledb.defaults.fetch_lobs = False


class OraclePoolManager:
    def __init__(self) -> None:
        self._pool: Optional[oracledb.AsyncConnectionPool] = None

    async def get_pool(self) -> oracledb.AsyncConnectionPool:
        if self._pool is None:
            self._pool = oracledb.create_pool_async(
                user=settings.oracle_user,
                password=settings.oracle_password,
                dsn=settings.oracle_dsn,
                min=settings.oracle_pool_min,
                max=settings.oracle_pool_max,
                increment=settings.oracle_pool_increment,
            )
        return self._pool

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[oracledb.AsyncConnection]:
        pool = await self.get_pool()
        async with pool.acquire() as connection:
            yield connection


oracle_pool = OraclePoolManager()
