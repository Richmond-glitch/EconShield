from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from models.fraud_detector import get_detector

router = APIRouter()

class DeclarationIn(BaseModel):
    declaration_id: str = Field(..., example="DEC-2025-04471")
    declared_value_usd: float = Field(..., gt=0)
    weight_kg: float = Field(..., gt=0)
    hs_code: str = Field(..., example="85")
    route: list[str] = Field(default=[])
    importer_age_days: Optional[int] = Field(default=365)
    duty_rate: Optional[float] = Field(default=0.15)
    value_deviation_ratio: Optional[float] = Field(default=1.0)
    num_line_items: Optional[int] = Field(default=1)
    transit_countries: Optional[int] = Field(default=0)
    days_in_transit: Optional[int] = Field(default=5)
    importer_tx_count: Optional[int] = Field(default=10)

class FraudAlertOut(BaseModel):
    declaration_id: str
    risk_score: float
    risk_level: str
    anomalies: list[str]
    estimated_revenue_loss: float
    confidence: float
    recommended_action: str

@router.post("/score", response_model=FraudAlertOut)
def score_declaration(payload: DeclarationIn):
    detector = get_detector()
    alert = detector.score(payload.model_dump())
    return FraudAlertOut(
        declaration_id=alert.declaration_id,
        risk_score=alert.risk_score,
        risk_level=alert.risk_level.value,
        anomalies=alert.anomalies,
        estimated_revenue_loss=alert.estimated_revenue_loss,
        confidence=alert.confidence,
        recommended_action=alert.recommended_action,
    )

@router.post("/batch", response_model=list[FraudAlertOut])
def batch_score(declarations: list[DeclarationIn]):
    if len(declarations) > 500:
        raise HTTPException(status_code=400, detail="Maximum 500 per batch.")
    detector = get_detector()
    alerts = detector.batch_score([d.model_dump() for d in declarations])
    return [
        FraudAlertOut(
            declaration_id=a.declaration_id,
            risk_score=a.risk_score,
            risk_level=a.risk_level.value,
            anomalies=a.anomalies,
            estimated_revenue_loss=a.estimated_revenue_loss,
            confidence=a.confidence,
            recommended_action=a.recommended_action,
        )
        for a in alerts
    ]

@router.get("/routes")
def get_risk_routes():
    from models.fraud_detector import SMUGGLING_ROUTES
    return [
        {
            "countries": sorted(list(countries)),
            "risk_weight": round(weight, 2),
            "pattern_description": description,
        }
        for countries, (weight, description) in SMUGGLING_ROUTES.items()
    ]
