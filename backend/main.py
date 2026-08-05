from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="EconShield API",
    description="Ghana National Economic Intelligence Platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

from routes import fraud, labour, health
app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(fraud.router,  prefix="/api/fraud",  tags=["Fraud"])
app.include_router(labour.router, prefix="/api/labour", tags=["Labour"])
