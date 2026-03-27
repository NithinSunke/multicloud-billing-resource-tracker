import json
import logging
from typing import Optional

import httpx

from app.core.config import settings
from app.db.redis_client import get_redis_client


logger = logging.getLogger(__name__)


class ExchangeRateService:
    CACHE_KEY_PREFIX = "fx-rate"

    async def get_conversion_rate(
        self,
        source_currency_code: str,
        target_currency_code: str = "USD",
    ) -> float:
        source_currency = (source_currency_code or "USD").strip().upper()
        target_currency = (target_currency_code or "USD").strip().upper()

        if source_currency == target_currency:
            return 1.0

        fallback_rate = self._get_fallback_rate(source_currency, target_currency)
        if fallback_rate is not None:
            return fallback_rate

        cached_rate = await self._get_cached_rate(source_currency, target_currency)
        if cached_rate is not None:
            return cached_rate

        provider_rate = await self._fetch_provider_rate(source_currency, target_currency)
        if provider_rate is not None:
            await self._set_cached_rate(source_currency, target_currency, provider_rate)
            return provider_rate

        raise ValueError(
            f"No currency conversion rate is available for {source_currency} -> {target_currency}."
        )

    def _build_cache_key(self, source_currency_code: str, target_currency_code: str) -> str:
        return f"{self.CACHE_KEY_PREFIX}:{source_currency_code}:{target_currency_code}"

    async def _get_cached_rate(
        self,
        source_currency_code: str,
        target_currency_code: str,
    ) -> Optional[float]:
        client = get_redis_client()
        cache_key = self._build_cache_key(source_currency_code, target_currency_code)
        try:
            cached_value = await client.get(cache_key)
        except Exception:
            logger.warning("Exchange-rate cache read failed for %s", cache_key, exc_info=True)
            return None
        finally:
            await client.aclose()

        if not cached_value:
            return None

        try:
            payload = json.loads(cached_value)
            return float(payload["rate"])
        except Exception:
            logger.warning("Exchange-rate cache payload was invalid for %s", cache_key, exc_info=True)
            return None

    async def _set_cached_rate(
        self,
        source_currency_code: str,
        target_currency_code: str,
        rate: float,
    ) -> None:
        client = get_redis_client()
        cache_key = self._build_cache_key(source_currency_code, target_currency_code)
        payload = json.dumps(
            {
                "source_currency_code": source_currency_code,
                "target_currency_code": target_currency_code,
                "rate": rate,
            }
        )
        try:
            await client.set(cache_key, payload, ex=settings.exchange_rate_cache_ttl_seconds)
        except Exception:
            logger.warning("Exchange-rate cache write failed for %s", cache_key, exc_info=True)
        finally:
            await client.aclose()

    async def _fetch_provider_rate(
        self,
        source_currency_code: str,
        target_currency_code: str,
    ) -> Optional[float]:
        try:
            async with httpx.AsyncClient(timeout=settings.exchange_rate_timeout_seconds) as client:
                response = await client.get(
                    settings.exchange_rate_api_url,
                    params={
                        "from": source_currency_code,
                        "to": target_currency_code,
                        "amount": 1,
                    },
                )
                response.raise_for_status()
        except Exception:
            logger.warning(
                "Exchange-rate provider lookup failed for %s -> %s",
                source_currency_code,
                target_currency_code,
                exc_info=True,
            )
            return None

        try:
            payload = response.json()
            rates = payload.get("rates", {})
            if target_currency_code not in rates:
                return None
            return float(rates[target_currency_code])
        except Exception:
            logger.warning(
                "Exchange-rate provider returned an invalid payload for %s -> %s",
                source_currency_code,
                target_currency_code,
                exc_info=True,
            )
            return None

    def _get_fallback_rate(
        self,
        source_currency_code: str,
        target_currency_code: str,
    ) -> Optional[float]:
        source_currency = source_currency_code.strip().upper()
        target_currency = target_currency_code.strip().upper()

        if source_currency == target_currency:
            return 1.0

        if target_currency == "USD":
            return settings.currency_rates_to_usd.get(source_currency)

        if source_currency == "USD":
            inverse_rate = settings.currency_rates_to_usd.get(target_currency)
            if inverse_rate:
                return 1 / inverse_rate

        source_to_usd = settings.currency_rates_to_usd.get(source_currency)
        target_to_usd = settings.currency_rates_to_usd.get(target_currency)
        if source_to_usd and target_to_usd:
            return source_to_usd / target_to_usd

        return None
