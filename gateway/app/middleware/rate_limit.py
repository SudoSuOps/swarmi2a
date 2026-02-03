"""
Rate Limiting Middleware
Basic IP-based rate limiting for all endpoints
"""
import time
from collections import defaultdict
from typing import Callable, Dict, Tuple
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from ..config import get_settings
import logging

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Simple in-memory rate limiter.
    For production, use Redis-backed rate limiting.
    """

    def __init__(self, app, requests_per_window: int = None, window_seconds: int = None):
        super().__init__(app)
        settings = get_settings()
        self.requests_per_window = requests_per_window or settings.RATE_LIMIT_REQUESTS
        self.window_seconds = window_seconds or settings.RATE_LIMIT_WINDOW
        # Store: {ip: [(timestamp, count), ...]}
        self.request_counts: Dict[str, list] = defaultdict(list)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Get client IP
        client_ip = self._get_client_ip(request)

        # Check rate limit
        if not self._is_allowed(client_ip):
            logger.warning(f"Rate limit exceeded for {client_ip}")
            return JSONResponse(
                status_code=429,
                content={
                    "error": "rate_limit_exceeded",
                    "message": f"Too many requests. Limit: {self.requests_per_window} per {self.window_seconds}s",
                    "retry_after": self.window_seconds
                },
                headers={"Retry-After": str(self.window_seconds)}
            )

        # Record request
        self._record_request(client_ip)

        # Process request
        response = await call_next(request)
        return response

    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP from request"""
        # Check X-Forwarded-For header (if behind proxy)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()

        # Check X-Real-IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        # Fall back to direct client
        if request.client:
            return request.client.host

        return "unknown"

    def _is_allowed(self, client_ip: str) -> bool:
        """Check if client is within rate limit"""
        now = time.time()
        window_start = now - self.window_seconds

        # Clean old entries
        self.request_counts[client_ip] = [
            t for t in self.request_counts[client_ip]
            if t > window_start
        ]

        # Check count
        return len(self.request_counts[client_ip]) < self.requests_per_window

    def _record_request(self, client_ip: str):
        """Record a request from client"""
        self.request_counts[client_ip].append(time.time())

    def cleanup(self):
        """Periodic cleanup of old entries"""
        now = time.time()
        window_start = now - self.window_seconds

        for ip in list(self.request_counts.keys()):
            self.request_counts[ip] = [
                t for t in self.request_counts[ip]
                if t > window_start
            ]
            if not self.request_counts[ip]:
                del self.request_counts[ip]


class RedisRateLimiter:
    """
    Redis-backed rate limiter for production use.
    Requires redis-py async client.
    """

    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self.redis_url = redis_url
        self.redis = None

    async def connect(self):
        """Connect to Redis"""
        import redis.asyncio as redis
        self.redis = redis.from_url(self.redis_url)

    async def is_allowed(
        self,
        key: str,
        limit: int,
        window: int
    ) -> Tuple[bool, int]:
        """
        Check if request is allowed and return remaining quota.
        Uses sliding window algorithm.
        """
        if not self.redis:
            await self.connect()

        now = time.time()
        window_start = now - window

        pipe = self.redis.pipeline()

        # Remove old entries
        pipe.zremrangebyscore(key, 0, window_start)

        # Count current entries
        pipe.zcard(key)

        # Add current request
        pipe.zadd(key, {str(now): now})

        # Set expiry
        pipe.expire(key, window)

        results = await pipe.execute()
        current_count = results[1]

        allowed = current_count < limit
        remaining = max(0, limit - current_count - 1)

        return allowed, remaining

    async def close(self):
        """Close Redis connection"""
        if self.redis:
            await self.redis.close()
