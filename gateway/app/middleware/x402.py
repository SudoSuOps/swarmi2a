"""
x402 Payment Required Middleware
Implements HTTP 402 Payment Required flow for paid endpoints
"""
import httpx
import json
import hashlib
from typing import Optional, Callable
from datetime import datetime, timedelta
from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from ..config import get_settings, get_pricing
import logging
import uuid

logger = logging.getLogger(__name__)


class X402PaymentMiddleware(BaseHTTPMiddleware):
    """
    Middleware that enforces x402 payments on protected routes.

    Flow:
    1. Request arrives at protected endpoint
    2. Check for X-Payment header
    3. If missing: return 402 with payment instructions
    4. If present: verify payment with facilitator
    5. If valid: allow request through
    6. If invalid: return 402
    """

    def __init__(self, app, protected_routes: list[str] = None):
        super().__init__(app)
        self.settings = get_settings()
        self.pricing = get_pricing()
        self.protected_routes = protected_routes or list(self.pricing.keys())

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Check if this route requires payment
        if not self._is_protected(path):
            return await call_next(request)

        # Get price for this endpoint
        price = self._get_price(path)
        if price is None:
            return await call_next(request)

        # Check for payment header
        payment_header = request.headers.get("X-Payment")

        if not payment_header:
            # Return 402 Payment Required
            return self._payment_required_response(path, price, request)

        # Verify payment with facilitator
        verification = await self._verify_payment(payment_header, price)

        if not verification["valid"]:
            logger.warning(f"Invalid payment for {path}: {verification.get('error')}")
            return self._payment_required_response(
                path, price, request,
                error=verification.get("error", "Payment verification failed")
            )

        # Payment valid - attach receipt to request state
        request.state.payment_receipt = verification.get("receipt")
        request.state.payment_amount = price

        # Process request
        response = await call_next(request)
        return response

    def _is_protected(self, path: str) -> bool:
        """Check if path requires payment"""
        for protected in self.protected_routes:
            if path.startswith(protected):
                return True
        return False

    def _get_price(self, path: str) -> Optional[float]:
        """Get price for endpoint"""
        for route, price in self.pricing.items():
            if path.startswith(route):
                return price
        return None

    def _payment_required_response(
        self,
        path: str,
        price: float,
        request: Request,
        error: Optional[str] = None
    ) -> JSONResponse:
        """Generate 402 Payment Required response"""

        # Calculate price in smallest unit (USDC has 6 decimals)
        price_micro = int(price * 1_000_000)

        # Generate unique payment ID
        payment_id = str(uuid.uuid4())

        # Build x402 payment request
        x402_payload = {
            "x402Version": 1,
            "schemes": [
                {
                    "scheme": "exact",
                    "network": self.settings.X402_NETWORK,
                    "maxAmountRequired": str(price_micro),
                    "resource": path,
                    "description": f"SwarmApedia {path.split('/')[-1]} request",
                    "mimeType": "application/json",
                    "payTo": self.settings.X402_PAY_TO,
                    "maxTimeoutSeconds": 300,
                    "asset": self.settings.X402_ASSET,
                    "extra": {
                        "payment_id": payment_id,
                        "service": "swarmi2a",
                        "endpoint": path
                    }
                }
            ],
            "error": error
        }

        headers = {
            "X-Payment-Required": json.dumps(x402_payload),
            "WWW-Authenticate": f'X402 realm="SwarmApedia", scheme="exact", network="{self.settings.X402_NETWORK}"'
        }

        body = {
            "error": "payment_required",
            "message": error or "Payment required to access this endpoint",
            "price_usd": price,
            "price_micro": price_micro,
            "payment_id": payment_id,
            "x402": x402_payload
        }

        return JSONResponse(
            status_code=402,
            content=body,
            headers=headers
        )

    async def _verify_payment(self, payment_header: str, expected_amount: float) -> dict:
        """Verify payment with x402 facilitator"""
        try:
            # Parse payment header
            payment_data = json.loads(payment_header)

            # Call facilitator to verify
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.settings.X402_FACILITATOR_URL}/verify",
                    json={
                        "payment": payment_data,
                        "expectedAmount": str(int(expected_amount * 1_000_000)),
                        "expectedPayTo": self.settings.X402_PAY_TO,
                        "network": self.settings.X402_NETWORK
                    }
                )

                if response.status_code == 200:
                    result = response.json()
                    return {
                        "valid": result.get("valid", False),
                        "receipt": result.get("receipt"),
                        "txHash": result.get("txHash")
                    }
                else:
                    return {
                        "valid": False,
                        "error": f"Facilitator returned {response.status_code}"
                    }

        except json.JSONDecodeError:
            return {"valid": False, "error": "Invalid payment header format"}
        except httpx.TimeoutException:
            return {"valid": False, "error": "Payment verification timeout"}
        except Exception as e:
            logger.error(f"Payment verification error: {e}")
            return {"valid": False, "error": str(e)}


class X402PaymentVerifier:
    """
    Standalone payment verifier for use outside middleware.
    Useful for testing and manual verification.
    """

    def __init__(self):
        self.settings = get_settings()

    async def create_payment_request(
        self,
        endpoint: str,
        amount_usd: float,
        description: str = None
    ) -> dict:
        """Create a payment request for an endpoint"""
        price_micro = int(amount_usd * 1_000_000)
        payment_id = str(uuid.uuid4())

        return {
            "x402Version": 1,
            "schemes": [{
                "scheme": "exact",
                "network": self.settings.X402_NETWORK,
                "maxAmountRequired": str(price_micro),
                "resource": endpoint,
                "description": description or f"SwarmApedia {endpoint}",
                "mimeType": "application/json",
                "payTo": self.settings.X402_PAY_TO,
                "maxTimeoutSeconds": 300,
                "asset": self.settings.X402_ASSET,
                "extra": {"payment_id": payment_id}
            }]
        }

    async def verify(self, payment_header: str, expected_amount: float) -> dict:
        """Verify a payment"""
        try:
            payment_data = json.loads(payment_header)

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.settings.X402_FACILITATOR_URL}/verify",
                    json={
                        "payment": payment_data,
                        "expectedAmount": str(int(expected_amount * 1_000_000)),
                        "expectedPayTo": self.settings.X402_PAY_TO,
                        "network": self.settings.X402_NETWORK
                    }
                )

                return response.json() if response.status_code == 200 else {
                    "valid": False,
                    "error": response.text
                }
        except Exception as e:
            return {"valid": False, "error": str(e)}
