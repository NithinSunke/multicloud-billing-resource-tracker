import asyncio

from app.db.redis_client import get_redis_client


async def main() -> None:
    client = get_redis_client()
    try:
        result = await client.ping()
    finally:
        await client.aclose()

    if result:
        print("Redis ping test successful")
    else:
        print("Redis ping test failed")


if __name__ == "__main__":
    asyncio.run(main())
