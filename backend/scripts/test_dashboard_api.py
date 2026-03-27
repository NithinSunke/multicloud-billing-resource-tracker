#!/usr/bin/env python3
"""
Phase 7 Validation: Dashboard API Test
"""
import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.dashboard_service import DashboardService


async def main() -> None:
    print("🚀 Phase 7: Dashboard API Validation")
    print("=" * 40)

    service = DashboardService()
    payload = await service.get_dashboard_metrics(user_id=21, month_start=date(2026, 3, 1))

    assert "total_cost" in payload
    assert "cost_by_provider" in payload
    assert "cost_trend" in payload
    assert "resource_summary" in payload

    print("✅ Dashboard API payload generated")
    print(f"✅ Total cost rows: {len(payload['total_cost'])}")
    print(f"✅ Cost by provider rows: {len(payload['cost_by_provider'])}")
    print(f"✅ Cost trend rows: {len(payload['cost_trend'])}")
    print(f"✅ Resource summary rows: {len(payload['resource_summary'])}")


if __name__ == "__main__":
    asyncio.run(main())
