"""
SwarmI2A Gateway - Main Application
Paid intelligence API for the ERC-8004 / x402 agent economy
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .middleware.x402 import X402PaymentMiddleware
from .middleware.rate_limit import RateLimitMiddleware
from .routes import v1, discovery, intake
from .utils.lineage import get_request_logger

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    settings = get_settings()
    logger.info(f"Starting {settings.SERVICE_NAME} v{settings.SERVICE_VERSION}")
    logger.info(f"ENS: {settings.ENS_NAME}")
    logger.info(f"Payment network: {settings.X402_NETWORK}")
    logger.info(f"Pay to: {settings.X402_PAY_TO}")

    # Initialize request logger
    get_request_logger()

    yield

    logger.info("Shutting down...")


# Create FastAPI app
settings = get_settings()

app = FastAPI(
    title="SwarmI2A Gateway",
    description="""
    ## SwarmApedia Intelligence API

    Structured, lineage-tracked intelligence for autonomous agents.

    ### Features
    - **Query**: Ask questions, get structured answers with claims and entities
    - **Compress**: Transform content into ontologies and key points
    - **Remember**: Store content with namespaces and tags
    - **Recall**: Retrieve by key or semantic search

    ### Payment
    Paid endpoints use the **x402** protocol. Send payment via the X-Payment header.

    ### ERC-8004
    This service is registered in the ERC-8004 agent economy.
    See `/.well-known/erc8004-registration.json` for the registration file.
    """,
    version=settings.SERVICE_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add rate limiting (applies to all routes)
app.add_middleware(RateLimitMiddleware)

# Add x402 payment middleware ONLY if payments are enabled
# MVP: Public infrastructure mode - payments disabled by default
if settings.PAYMENTS_ENABLED:
    logger.info("Payment middleware ENABLED - x402 payments required for /v1/* endpoints")
    app.add_middleware(
        X402PaymentMiddleware,
        protected_routes=["/v1/query", "/v1/compress", "/v1/remember", "/v1/recall"]
    )
else:
    logger.info("Payment middleware DISABLED - public infrastructure mode")

# Include routers
app.include_router(discovery.router)
app.include_router(v1.router)
app.include_router(intake.router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_error",
            "message": "An internal error occurred",
            "timestamp": str(__import__('datetime').datetime.utcnow().isoformat())
        }
    )


@app.get("/")
async def root():
    """Root endpoint - service info"""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "ens": settings.ENS_NAME,
        "docs": "/docs",
        "health": "/health",
        "capabilities": "/.well-known/swarmi2a-capabilities.json",
        "registration": "/.well-known/erc8004-registration.json",
        "agent_card": "/.well-known/agent-card.json"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )
