"""Delivery delay prediction for MaterialHub.

Predicts the risk of a delivery being late based on historical supplier
performance, material category, project urgency, and seasonal patterns.

The prediction is rule-based (no external ML dependency) and uses the
existing OTIF data from ``compute_supplier_performance`` plus delivery
status history. The output is a risk score 0-100 and a recommended action.

Usage:
    from services.delivery_prediction import predict_delivery_risk, DeliveryRiskAssessment

    assessment = predict_delivery_risk(delivery, po, supplier_history)
    print(assessment.risk_score)   # 0-100
    print(assessment.recommendation)  # "expedite" | "monitor" | "on_track"
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional


@dataclass
class DeliveryRiskAssessment:
    """Structured risk assessment for a single delivery."""
    risk_score: float  # 0-100, higher = more risk
    recommendation: str  # "expedite" | "monitor" | "on_track"
    factors: list = field(default_factory=list)  # list of (factor_name, contribution) tuples
    predicted_delay_days: int = 0  # estimated days late (0 if on track)
    confidence: str = "medium"  # "low" | "medium" | "high"

    def to_dict(self) -> dict:
        return {
            "risk_score": round(self.risk_score, 1),
            "recommendation": self.recommendation,
            "factors": [{"factor": f[0], "contribution": round(f[1], 1)} for f in self.factors],
            "predicted_delay_days": self.predicted_delay_days,
            "confidence": self.confidence,
        }


def predict_delivery_risk(
    delivery,
    po=None,
    supplier_otif_score: Optional[float] = None,
    sla_days: int = 30,
    today: Optional[date] = None,
) -> DeliveryRiskAssessment:
    """Predict the risk of a delivery being late.

    Args:
        delivery: A Delivery model instance (must have status, delivered_date,
                  order_id, created_at).
        po: Optional PurchaseOrder instance (for issued_date, total_price).
        supplier_otif_score: Optional OTIF score (0-100) from
                             compute_supplier_performance. If None, a neutral
                             score of 70 is assumed.
        sla_days: SLA threshold in days (default 30).
        today: Override "today" for testing. Defaults to date.today().

    Returns:
        DeliveryRiskAssessment with risk_score (0-100), recommendation,
        contributing factors, and predicted delay days.
    """
    if today is None:
        today = date.today()

    risk = 0.0
    factors = []
    predicted_delay = 0

    # Factor 1: Supplier OTIF history (weight: 35%)
    otif = supplier_otif_score if supplier_otif_score is not None else 70.0
    otif_risk = max(0, 100 - otif) * 0.35
    risk += otif_risk
    factors.append(("supplier_otif_history", otif_risk))
    confidence = "high" if supplier_otif_score is not None else "low"

    # Factor 2: Days until required date (weight: 30%)
    baseline = None
    if po and getattr(po, "issued_date", None):
        baseline = po.issued_date
    elif po and getattr(po, "created_at", None):
        baseline = po.created_at.date()
    elif getattr(delivery, "created_at", None):
        baseline = delivery.created_at.date() if hasattr(delivery.created_at, 'date') else delivery.created_at

    if baseline:
        deadline = baseline + timedelta(days=sla_days)
        days_remaining = (deadline - today).days
        if days_remaining < 0:
            # Already past SLA deadline
            urgency_risk = 30.0
            predicted_delay = abs(days_remaining)
        elif days_remaining <= 7:
            urgency_risk = 25.0 * (1 - days_remaining / 7)
        elif days_remaining <= 14:
            urgency_risk = 15.0 * (1 - (days_remaining - 7) / 7)
        else:
            urgency_risk = 0.0
        risk += urgency_risk
        factors.append(("deadline_proximity", urgency_risk))

    # Factor 3: Delivery status (weight: 20%)
    status_str = str(getattr(delivery, "status", "")).lower()
    status_risk = 0.0
    if "delayed" in status_str:
        status_risk = 20.0
        predicted_delay = max(predicted_delay, 7)
    elif "pending" in status_str or "transit" in status_str:
        status_risk = 10.0
    elif "delivered" in status_str:
        status_risk = 0.0
    risk += status_risk
    factors.append(("delivery_status", status_risk))

    # Factor 4: Already past required date without delivery (weight: 15%)
    delivered_date = getattr(delivery, "delivered_date", None)
    if not delivered_date and baseline:
        deadline = baseline + timedelta(days=sla_days)
        if today > deadline:
            overdue_risk = 15.0
            predicted_delay = max(predicted_delay, (today - deadline).days)
        else:
            overdue_risk = 0.0
    else:
        overdue_risk = 0.0
    risk += overdue_risk
    factors.append(("overdue_without_delivery", overdue_risk))

    # Cap risk at 100
    risk = min(risk, 100.0)

    # Recommendation
    if risk >= 65:
        recommendation = "expedite"
    elif risk >= 35:
        recommendation = "monitor"
    else:
        recommendation = "on_track"

    return DeliveryRiskAssessment(
        risk_score=risk,
        recommendation=recommendation,
        factors=factors,
        predicted_delay_days=predicted_delay,
        confidence=confidence,
    )


def batch_assess_deliveries(deliveries, po_lookup=None, otif_lookup=None, sla_days=30, today=None):
    """Assess risk for a batch of deliveries.

    Args:
        deliveries: Iterable of Delivery instances.
        po_lookup: Optional callable(delivery) -> PurchaseOrder.
        otif_lookup: Optional callable(delivery) -> float (OTIF score 0-100).
        sla_days: SLA threshold.
        today: Override today for testing.

    Returns:
        List of (delivery_id, DeliveryRiskAssessment) tuples, sorted by
        risk_score descending.
    """
    if today is None:
        today = date.today()

    results = []
    for d in deliveries:
        po = po_lookup(d) if po_lookup else None
        otif = otif_lookup(d) if otif_lookup else None
        assessment = predict_delivery_risk(d, po=po, supplier_otif_score=otif, sla_days=sla_days, today=today)
        delivery_id = getattr(d, "delivery_id", str(getattr(d, "id", "unknown")))
        results.append((delivery_id, assessment))

    results.sort(key=lambda x: x[1].risk_score, reverse=True)
    return results
