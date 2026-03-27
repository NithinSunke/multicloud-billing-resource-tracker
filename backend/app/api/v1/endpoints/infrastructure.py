from fastapi import APIRouter

from app.db.oracle import oracle_pool
from app.db.redis_client import get_redis_client

router = APIRouter(prefix="/infrastructure")


@router.get("/oracle-test")
async def test_oracle_connection() -> dict:
    async with oracle_pool.connection() as connection:
        async with connection.cursor() as cursor:
            await cursor.execute("SELECT 'CONNECTED' AS status FROM dual")
            row = await cursor.fetchone()

    return {"oracle_status": row[0]}


@router.get("/redis-test")
async def test_redis_connection() -> dict:
    client = get_redis_client()
    try:
        result = await client.ping()
    finally:
        await client.aclose()

    return {"redis_status": "PONG" if result else "FAILED"}
