from __future__ import annotations

import warnings
from dataclasses import dataclass
from enum import Enum
from typing import Any, cast

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

class RiskLevel(str, Enum):
    LOW      = "LOW"
    MEDIUM   = "MEDIUM"
    HIGH     = "HIGH"
    CRITICAL = "CRITICAL"

@dataclass
class FraudAlert:
    declaration_id: str
    risk_score: float
    risk_level: RiskLevel
    anomalies: list[str]
    estimated_revenue_loss: float
    confidence: float
    recommended_action: str

SMUGGLING_ROUTES: dict[frozenset[str], tuple[float, str]] = {
    frozenset(["GH","CN","AE"]): (0.72, "Value triangulation via Dubai"),
    frozenset(["GH","NG","CN"]): (0.65, "Re-export under-invoicing via Nigeria"),
    frozenset(["GH","BJ","EU"]): (0.58, "Mis-classification via Benin"),
    frozenset(["GH","TG","FR"]): (0.50, "Informal re-export via Togo"),
    frozenset(["GH","CI","US"]): (0.44, "Certificate fraud via Ivory Coast"),
}

HS_BENCHMARKS: dict[str, tuple[float, float]] = {
    "84": (2.5,  180.0),
    "85": (1.8,  220.0),
    "61": (3.0,   40.0),
    "27": (0.2,    1.5),
    "87": (4.0,  350.0),
    "39": (0.8,   15.0),
    "71": (50.0, 9999.0),
    "30": (5.0,  500.0),
}

class CustomsFraudDetector:
    def __init__(self) -> None:
        from sklearn.ensemble import IsolationForest as SklearnIsolationForest
        from sklearn.preprocessing import StandardScaler as SklearnStandardScaler

        scaler_cls = cast(Any, SklearnStandardScaler)
        isolation_forest_cls = cast(Any, SklearnIsolationForest)
        self.scaler: Any = scaler_cls()
        self.model: Any = isolation_forest_cls(
            n_estimators=200,
            contamination=0.08,
            max_features=0.8,
            random_state=42,
        )
        self._fitted: bool = False

    def _features(self, df: pd.DataFrame) -> np.ndarray:
        f = pd.DataFrame(index=df.index)
        f["declared_value"]    = df["declared_value_usd"].clip(0)
        f["weight_kg"]         = df["weight_kg"].clip(0.01)
        f["value_per_kg"]      = f["declared_value"] / f["weight_kg"]
        f["num_line_items"]    = df.get("num_line_items",    pd.Series(1,   index=df.index))
        f["transit_countries"] = df.get("transit_countries", pd.Series(0,   index=df.index))
        f["days_in_transit"]   = df.get("days_in_transit",   pd.Series(5,   index=df.index))
        f["importer_tx_count"] = df.get("importer_tx_count", pd.Series(10,  index=df.index))
        f["importer_age_days"] = df.get("importer_age_days", pd.Series(365, index=df.index))
        f["value_deviation"]   = df.get("value_deviation_ratio", pd.Series(1.0, index=df.index))
        return f.fillna(0).values

    def fit(self, declarations: pd.DataFrame) -> CustomsFraudDetector:
        X = self._features(declarations)
        self.scaler.fit(X)
        self.model.fit(self.scaler.transform(X))
        self._fitted = True
        return self

    def fit_synthetic(self, n: int = 6000) -> CustomsFraudDetector:
        rng = np.random.default_rng(42)
        data = {
            "declared_value_usd":    rng.lognormal(10, 2, n),
            "weight_kg":             rng.lognormal(5, 1.5, n),
            "num_line_items":        rng.integers(1, 20, n).astype(float),
            "transit_countries":     rng.integers(0, 3, n).astype(float),
            "days_in_transit":       rng.integers(2, 45, n).astype(float),
            "importer_tx_count":     rng.integers(1, 500, n).astype(float),
            "importer_age_days":     rng.integers(30, 3650, n).astype(float),
            "value_deviation_ratio": rng.normal(1.0, 0.15, n),
        }
        df = pd.DataFrame(data)
        fraud_idx = rng.choice(n, size=int(n * 0.08), replace=False)
        df.loc[fraud_idx, "declared_value_usd"]    *= rng.uniform(0.05, 0.35, len(fraud_idx))
        df.loc[fraud_idx, "transit_countries"]     += rng.integers(2, 5, len(fraud_idx))
        df.loc[fraud_idx, "value_deviation_ratio"]  = rng.uniform(0.05, 0.4, len(fraud_idx))
        df.loc[fraud_idx, "importer_age_days"]      = rng.integers(5, 60, len(fraud_idx)).astype(float)
        return self.fit(df)

    def score(self, declaration: dict[str, Any]) -> FraudAlert:
        if not self._fitted:
            self.fit_synthetic()
        row = pd.DataFrame([declaration])
        X_s = self.scaler.transform(self._features(row))
        if_score = float(self.model.decision_function(X_s)[0])
        ml_risk  = float(np.clip((0.5 - if_score) * 100, 0, 100))
        anomalies: list[str] = []
        rule_penalty = 0.0
        hs  = str(declaration.get("hs_code", "00"))[:2]
        vpk = declaration["declared_value_usd"] / max(declaration["weight_kg"], 0.01)
        if hs in HS_BENCHMARKS:
            lo, hi = HS_BENCHMARKS[hs]
            if vpk < lo * 0.35:
                anomalies.append(f"Declared value/kg (${vpk:.2f}) is {lo/vpk:.1f}x below HS {hs} minimum benchmark (${lo}/kg)")
                rule_penalty += 25
            elif vpk > hi * 2.5:
                anomalies.append(f"Declared value/kg (${vpk:.2f}) exceeds HS {hs} upper benchmark (${hi}/kg) by 2.5x")
                rule_penalty += 15
        route_set = frozenset(c.strip().upper() for c in declaration.get("route", []))
        for known, (weight, pattern) in SMUGGLING_ROUTES.items():
            if known.issubset(route_set):
                anomalies.append(f"Route matches flagged corridor: {pattern} ({'->'.join(sorted(route_set))})")
                rule_penalty += weight * 30
                break
        age = declaration.get("importer_age_days", 999)
        val = declaration["declared_value_usd"]
        if age < 90 and val > 50000:
            anomalies.append(f"High-value shipment (${val:,.0f}) from importer registered only {age} days ago")
            rule_penalty += 20
        dev = declaration.get("value_deviation_ratio", 1.0)
        if dev < 0.4:
            anomalies.append(f"Declared value is {(1 - dev) * 100:.0f}% below peer-shipment median")
            rule_penalty += 18
        if not anomalies:
            anomalies.append("No rule triggers — ML statistical pattern anomaly detected")
        risk_score = float(np.clip(ml_risk * 0.55 + rule_penalty * 0.45, 0, 100))
        confidence = float(np.clip(0.50 + abs(if_score) * 0.8, 0.50, 0.97))
        expected   = declaration["declared_value_usd"] / max(dev, 0.1)
        rev_loss   = round(max(expected - declaration["declared_value_usd"], 0) * declaration.get("duty_rate", 0.15), 2)
        if risk_score >= 80:
            level  = RiskLevel.CRITICAL
            action = "HOLD — Mandatory physical inspection and financial investigation"
        elif risk_score >= 60:
            level  = RiskLevel.HIGH
            action = "ESCALATE — Full documentary review and independent valuation audit"
        elif risk_score >= 35:
            level  = RiskLevel.MEDIUM
            action = "MONITOR — Flag for post-clearance audit within 30 days"
        else:
            level  = RiskLevel.LOW
            action = "CLEAR — Standard processing; no intervention required"
        return FraudAlert(
            declaration_id=declaration.get("declaration_id", "UNKNOWN"),
            risk_score=round(risk_score, 1),
            risk_level=level,
            anomalies=anomalies,
            estimated_revenue_loss=rev_loss,
            confidence=round(confidence, 3),
            recommended_action=action,
        )

    def batch_score(self, declarations: list[dict[str, Any]]) -> list[FraudAlert]:
        return [self.score(d) for d in declarations]

_detector_instance: CustomsFraudDetector | None = None

def get_detector() -> CustomsFraudDetector:
    global _detector_instance
    if _detector_instance is None:
        _detector_instance = CustomsFraudDetector()
        _detector_instance.fit_synthetic()
    return _detector_instance
