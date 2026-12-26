"""Deployment entrypoint. Seed an empty catalogue, preserving existing commerce data."""
import os
import uvicorn
from .db import Database
from .seed import seed

def main():
    if os.getenv("TWIGGY_REQUIRE_POSTGRES") == "true" and not os.getenv("DATABASE_URL", "").startswith(("postgresql://", "postgres://")):
        raise RuntimeError("DATABASE_URL must be configured for this deployment")
    db = Database()
    with db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    if count == 0:
        seed(db)
    elif count != 3000:
        raise RuntimeError("Incomplete catalogue. Run python -m twiggy.seed before starting.")
    uvicorn.run("twiggy.app:create_app",factory=True,host=os.getenv("HOST","0.0.0.0"),
                port=int(os.getenv("PORT","8000")),workers=1)

if __name__=="__main__":
    main()
