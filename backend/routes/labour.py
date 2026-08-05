from fastapi import APIRouter
from pydantic import BaseModel, Field
from typing import Optional
from models.labour_forecaster import get_forecaster, SECTOR_PROFILES

router = APIRouter()

GHANA_BASELINE_2023 = {
    "Agriculture & Agri-tech":  4920000,
    "Trade & Retail":           2610000,
    "Public Administration":    1150000,
    "Education":                 720000,
    "Healthcare":                310000,
    "Construction":              680000,
    "Manufacturing":             680000,
    "Energy & Mining":           280000,
    "Financial Services":        195000,
    "Technology & ICT":          125000,
}

class ForecastRequest(BaseModel):
    employment_by_sector: Optional[dict[str, int]] = Field(default=None)
    gdp_growth_rate: float = Field(default=0.048, ge=0, le=0.30)
    digitisation_index: float = Field(default=0.38, ge=0, le=1.0)

class ForecastOut(BaseModel):
    sector: str
    current_employment: int
    forecast_12m: int
    forecast_36m: int
    net_change_12m: int
    net_change_36m: int
    displacement_risk: float
    training_priority: str
    skills_gap: list[str]
    emerging_roles: list[str]
    interpretation: str

@router.post("/forecast", response_model=list[ForecastOut])
def labour_forecast(payload: ForecastRequest):
    forecaster = get_forecaster()
    employment = payload.employment_by_sector or GHANA_BASELINE_2023
    results = forecaster.national_scan(
        employment,
        gdp=payload.gdp_growth_rate,
        digitisation=payload.digitisation_index,
    )
    return [
        ForecastOut(
            sector=r.sector,
            current_employment=r.current_employment,
            forecast_12m=r.forecast_12m,
            forecast_36m=r.forecast_36m,
            net_change_12m=r.net_change_12m,
            net_change_36m=r.net_change_36m,
            displacement_risk=r.displacement_risk,
            training_priority=r.training_priority,
            skills_gap=r.skills_gap,
            emerging_roles=r.emerging_roles,
            interpretation=r.interpretation,
        )
        for r in results
    ]

@router.get("/sectors")
def list_sectors():
    return [
        {
            "sector": name,
            "ghana_employment_2023": GHANA_BASELINE_2023.get(name, 0),
            "base_growth_rate": profile["base_growth"],
            "automation_risk": profile["automation_risk"],
            "skills_gap": profile["skills_gap"],
            "emerging_roles": profile["emerging_roles"],
        }
        for name, profile in SECTOR_PROFILES.items()
    ]

@router.get("/snapshot")
def ghana_snapshot():
    total = sum(GHANA_BASELINE_2023.values())
    return {
        "source": "Ghana Statistical Service (GSS) AHIES Q3 2023 + 2021 PHC",
        "reference_year": 2023,
        "total_labour_force": 13900000,
        "total_employed": total,
        "unemployment_rate_pct": 3.92,
        "informal_sector_share_pct": 80.1,
        "sectors": [
            {"sector": k, "employed": v, "share_pct": round(v / total * 100, 1)}
            for k, v in GHANA_BASELINE_2023.items()
        ],
    }
