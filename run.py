"""Run Q-Guardian server."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "src.q_guardian.main:app",
        host="0.0.0.0",
        port=8080,
        reload=True,
        # The app resolves forwarded headers itself (RATE_LIMIT_TRUSTED_PROXIES).
        proxy_headers=False,
    )
