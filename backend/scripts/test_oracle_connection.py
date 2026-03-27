import asyncio

from app.db.oracle import oracle_pool


async def main() -> None:
    async with oracle_pool.connection() as connection:
        async with connection.cursor() as cursor:
            await cursor.execute("SELECT sysdate FROM dual")
            row = await cursor.fetchone()
    print("DB connection successful")
    print(f"Oracle sysdate: {row[0]}")


if __name__ == "__main__":
    asyncio.run(main())
