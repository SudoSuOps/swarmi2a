"""
SwarmI2A Gateway Configuration
"""
import os
from pydantic_settings import BaseSettings
from typing import Optional
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings from environment variables"""

    # Service Identity
    SERVICE_NAME: str = "swarmi2a-gateway"
    SERVICE_VERSION: str = "1.0.0"
    ENS_NAME: str = "swarmi2a.eth"

    # Internal SwarmApedia API (over Tailscale)
    INTERNAL_SWARMAPEDIA_URL: str = "http://100.84.30.79:8402"
    INTERNAL_SHARED_SECRET: str = os.getenv("INTERNAL_SHARED_SECRET", "changeme-in-production")

    # x402 Payment Configuration
    X402_PAY_TO: str = os.getenv("X402_PAY_TO", "0x0000000000000000000000000000000000000000")
    X402_NETWORK: str = os.getenv("X402_NETWORK", "eip155:84532")  # Base Sepolia
    X402_FACILITATOR_URL: str = os.getenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    X402_ASSET: str = os.getenv("X402_ASSET", "0x036CbD53842c5426634e7929541eC2318f3dCF7e")  # USDC on Base Sepolia

    # Pricing (in USD, micro-units for precision)
    PRICE_QUERY: float = float(os.getenv("PRICE_QUERY", "0.002"))
    PRICE_COMPRESS: float = float(os.getenv("PRICE_COMPRESS", "0.005"))
    PRICE_REMEMBER: float = float(os.getenv("PRICE_REMEMBER", "0.001"))
    PRICE_RECALL: float = float(os.getenv("PRICE_RECALL", "0.001"))

    # Payment Mode (MVP: disabled for public infrastructure)
    PAYMENTS_ENABLED: bool = os.getenv("PAYMENTS_ENABLED", "false").lower() == "true"

    # Rate Limiting (applies to all requests in free mode)
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))  # Conservative for MVP
    RATE_LIMIT_WINDOW: int = int(os.getenv("RATE_LIMIT_WINDOW", "60"))  # seconds
    RATE_LIMIT_DAILY: int = int(os.getenv("RATE_LIMIT_DAILY", "1000"))  # Per day

    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8420"))
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: Optional[str] = os.getenv("LOG_FILE", "/var/log/swarmi2a/gateway.log")

    # Database (SQLite for request indexing)
    SQLITE_PATH: str = os.getenv("SQLITE_PATH", "/var/lib/swarmi2a/requests.db")

    # Public URLs
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "https://swarmi2a.eth.limo")

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()


# Pricing map for x402 middleware
def get_pricing():
    settings = get_settings()
    return {
        "/v1/query": settings.PRICE_QUERY,
        "/v1/compress": settings.PRICE_COMPRESS,
        "/v1/remember": settings.PRICE_REMEMBER,
        "/v1/recall": settings.PRICE_RECALL,
    }
