from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

import numpy as np

@dataclass
class LabourForecast:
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

class SectorProfile(TypedDict):
    base_growth: float
    automation_risk: float
    skills_gap: list[str]
    emerging_roles: list[str]


SECTOR_PROFILES: dict[str, SectorProfile] = {
    "Technology & ICT":        {"base_growth":0.12,"automation_risk":0.15,"skills_gap":["Cloud Architecture","Cybersecurity","AI/ML Engineering","Data Engineering"],"emerging_roles":["AI Governance Officer","Prompt Engineer","Digital Twin Analyst"]},
    "Financial Services":      {"base_growth":0.04,"automation_risk":0.38,"skills_gap":["RegTech Compliance","Quantitative Analysis","Digital Payments","AML Analytics"],"emerging_roles":["Open Banking Developer","ESG Risk Analyst","Crypto Compliance Officer"]},
    "Agriculture & Agri-tech": {"base_growth":0.03,"automation_risk":0.55,"skills_gap":["Precision Agriculture","Supply Chain Logistics","Cold-Chain Management","AgriData Analysis"],"emerging_roles":["Drone Fleet Operator","AgriData Scientist","Carbon Credit Auditor"]},
    "Manufacturing":           {"base_growth":0.02,"automation_risk":0.62,"skills_gap":["Robotics Maintenance","Quality Systems ISO","Industrial IoT","Lean Manufacturing"],"emerging_roles":["Cobotic Technician","Additive Mfg Specialist","Digital Maintenance Eng"]},
    "Healthcare":              {"base_growth":0.08,"automation_risk":0.12,"skills_gap":["Telemedicine","Health Informatics","Community Health Work","Mental Health Counselling"],"emerging_roles":["Digital Health Coach","Genomics Data Analyst","Pandemic Planner"]},
    "Construction":            {"base_growth":0.05,"automation_risk":0.35,"skills_gap":["BIM Modelling","Green Building","Project Mgmt PMI","Structural Engineering"],"emerging_roles":["Climate Resilience Eng","Smart City Planner","Offsite Construction Coord"]},
    "Trade & Retail":          {"base_growth":0.02,"automation_risk":0.48,"skills_gap":["E-commerce Operations","Last-Mile Logistics","Customer Analytics","Digital Marketing"],"emerging_roles":["Sustainability Sourcing Mgr","AR/VR Retail Designer","Micro-Fulfilment Analyst"]},
    "Education":               {"base_growth":0.04,"automation_risk":0.08,"skills_gap":["EdTech Integration","STEM Instruction","Special Needs Education","Curriculum Design"],"emerging_roles":["Learning Experience Designer","AI Tutor Systems Mgr","Career Pathway Advisor"]},
    "Energy & Mining":         {"base_growth":0.06,"automation_risk":0.40,"skills_gap":["Renewable Energy Systems","Environmental Compliance","Grid Management","Battery Technology"],"emerging_roles":["Battery Storage Engineer","Just Transition Coord","Smart Grid Analyst"]},
    "Public Administration":   {"base_growth":0.01,"automation_risk":0.30,"skills_gap":["GovTech e-Services","Policy Analytics","Procurement Mgmt","Change Management"],"emerging_roles":["Chief Digital Officer","Algorithmic Audit Advisor","Open Data Curator"]},
}

class LabourForecaster:
    def forecast_sector(self, sector: str, current_employment: int, gdp: float = 0.04, digitisation: float = 0.45) -> LabourForecast:
        if sector not in SECTOR_PROFILES:
            raise ValueError(f"Unknown sector: {sector}")
        p = SECTOR_PROFILES[sector]
        gdp_factor = 1 + (gdp - 0.03) * 2.0
        net_12m = (p["base_growth"] - p["automation_risk"] * digitisation * 0.3) * gdp_factor
        net_36m = net_12m * 2.8
        f12 = int(current_employment * (1 + net_12m))
        f36 = int(current_employment * (1 + net_36m))
        displacement = float(np.clip(p["automation_risk"] * digitisation + max(-net_36m, 0), 0.0, 1.0))
        if displacement > 0.55:
            priority = "URGENT"
            interp = "Over half the workforce faces structural displacement. Proactive reskilling required within 6 months."
        elif displacement > 0.30:
            priority = "HIGH"
            interp = "Significant automation pressure. Structured TVET intervention recommended before displacement accelerates."
        elif displacement > 0.15:
            priority = "MODERATE"
            interp = "Moderate displacement risk. Targeted upskilling pathways sufficient if deployed within 18 months."
        else:
            priority = "LOW"
            interp = "Sector growing faster than automation displaces workers. Monitor skills gap and support organic acquisition."
        return LabourForecast(
            sector=sector,
            current_employment=current_employment,
            forecast_12m=f12,
            forecast_36m=f36,
            net_change_12m=f12 - current_employment,
            net_change_36m=f36 - current_employment,
            displacement_risk=round(displacement, 3),
            training_priority=priority,
            skills_gap=p["skills_gap"],
            emerging_roles=p["emerging_roles"],
            interpretation=interp,
        )

    def national_scan(self, employment_by_sector: dict[str, int], gdp: float = 0.04, digitisation: float = 0.45) -> list[LabourForecast]:
        results = [self.forecast_sector(s, e, gdp, digitisation) for s, e in employment_by_sector.items() if s in SECTOR_PROFILES]
        return sorted(results, key=lambda r: r.displacement_risk, reverse=True)

_forecaster_instance: LabourForecaster | None = None

def get_forecaster() -> LabourForecaster:
    global _forecaster_instance
    if _forecaster_instance is None:
        _forecaster_instance = LabourForecaster()
    return _forecaster_instance
