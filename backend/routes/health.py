from fastapi import APIRouter
from datetime import datetime

router = APIRouter()

@router.get("/health")
def health():
    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "modules": {"fraud_detection": "active", "labour_forecasting": "active"},
    }

@router.get("/info")
def info():
    return {
        "platform": "EconShield — Ghana National Economic Intelligence Platform",
        "version": "1.0.0",
        "authority": "Ghana Revenue Authority (GRA) / Ministry of Finance",
    }
