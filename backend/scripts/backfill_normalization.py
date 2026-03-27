#!/usr/bin/env python3
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.normalization_backfill_service import NormalizationBackfillService


async def main() -> None:
    service = NormalizationBackfillService()
    resource_result = await service.backfill_resources()
    cost_result = await service.backfill_costs()

    print("Normalization backfill completed")
    print(
        {
            "resources": resource_result,
            "costs": cost_result,
        }
    )


if __name__ == "__main__":
    asyncio.run(main())
