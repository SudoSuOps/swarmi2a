"""
Lineage and Request Tracking Utilities
"""
import uuid
import json
import sqlite3
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path
from contextlib import contextmanager

from ..config import get_settings

logger = logging.getLogger(__name__)


def generate_request_id() -> str:
    """Generate unique request ID"""
    return f"req_{uuid.uuid4().hex[:16]}"


def generate_run_id() -> str:
    """Generate unique run/lineage ID"""
    return f"run_{uuid.uuid4().hex[:12]}"


class RequestLogger:
    """
    Structured request logging with SQLite indexing.
    """

    def __init__(self):
        self.settings = get_settings()
        self.db_path = self.settings.SQLITE_PATH
        self._init_db()

    def _init_db(self):
        """Initialize SQLite database"""
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

            with self._get_connection() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS requests (
                        id TEXT PRIMARY KEY,
                        endpoint TEXT NOT NULL,
                        method TEXT NOT NULL,
                        client_ip TEXT,
                        payment_receipt TEXT,
                        payment_amount REAL,
                        response_status INTEGER,
                        response_time_ms REAL,
                        lineage_json TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_requests_endpoint
                    ON requests(endpoint)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_requests_created
                    ON requests(created_at)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_requests_client
                    ON requests(client_ip)
                """)

        except Exception as e:
            logger.error(f"Failed to initialize request DB: {e}")

    @contextmanager
    def _get_connection(self):
        """Get SQLite connection context manager"""
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def log_request(
        self,
        request_id: str,
        endpoint: str,
        method: str,
        client_ip: str,
        payment_receipt: Optional[str] = None,
        payment_amount: Optional[float] = None,
        response_status: int = 200,
        response_time_ms: float = 0.0,
        lineage: Optional[Dict[str, Any]] = None
    ):
        """Log a request to SQLite and stdout"""
        try:
            # SQLite insert
            with self._get_connection() as conn:
                conn.execute("""
                    INSERT INTO requests
                    (id, endpoint, method, client_ip, payment_receipt,
                     payment_amount, response_status, response_time_ms, lineage_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    request_id,
                    endpoint,
                    method,
                    client_ip,
                    payment_receipt,
                    payment_amount,
                    response_status,
                    response_time_ms,
                    json.dumps(lineage) if lineage else None
                ))

            # Structured JSON log to stdout
            log_entry = {
                "timestamp": datetime.utcnow().isoformat(),
                "request_id": request_id,
                "endpoint": endpoint,
                "method": method,
                "client_ip": client_ip,
                "payment": {
                    "receipt": payment_receipt,
                    "amount": payment_amount
                } if payment_receipt else None,
                "response": {
                    "status": response_status,
                    "time_ms": response_time_ms
                },
                "lineage": lineage
            }

            print(json.dumps(log_entry))

            # Also write to log file if configured
            if self.settings.LOG_FILE:
                try:
                    Path(self.settings.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
                    with open(self.settings.LOG_FILE, "a") as f:
                        f.write(json.dumps(log_entry) + "\n")
                except Exception as e:
                    logger.error(f"Failed to write log file: {e}")

        except Exception as e:
            logger.error(f"Failed to log request: {e}")

    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a logged request by ID"""
        try:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    "SELECT * FROM requests WHERE id = ?",
                    (request_id,)
                )
                row = cursor.fetchone()
                if row:
                    return {
                        "id": row[0],
                        "endpoint": row[1],
                        "method": row[2],
                        "client_ip": row[3],
                        "payment_receipt": row[4],
                        "payment_amount": row[5],
                        "response_status": row[6],
                        "response_time_ms": row[7],
                        "lineage": json.loads(row[8]) if row[8] else None,
                        "created_at": row[9]
                    }
        except Exception as e:
            logger.error(f"Failed to get request: {e}")
        return None

    def get_stats(self, hours: int = 24) -> Dict[str, Any]:
        """Get request statistics"""
        try:
            with self._get_connection() as conn:
                cursor = conn.execute("""
                    SELECT
                        COUNT(*) as total,
                        SUM(CASE WHEN payment_receipt IS NOT NULL THEN 1 ELSE 0 END) as paid,
                        SUM(COALESCE(payment_amount, 0)) as revenue,
                        AVG(response_time_ms) as avg_time,
                        COUNT(DISTINCT client_ip) as unique_clients
                    FROM requests
                    WHERE created_at > datetime('now', ?)
                """, (f"-{hours} hours",))

                row = cursor.fetchone()
                return {
                    "period_hours": hours,
                    "total_requests": row[0] or 0,
                    "paid_requests": row[1] or 0,
                    "total_revenue_usd": row[2] or 0.0,
                    "avg_response_ms": row[3] or 0.0,
                    "unique_clients": row[4] or 0
                }
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {}


# Singleton instance
_logger: Optional[RequestLogger] = None


def get_request_logger() -> RequestLogger:
    """Get or create RequestLogger instance"""
    global _logger
    if _logger is None:
        _logger = RequestLogger()
    return _logger
