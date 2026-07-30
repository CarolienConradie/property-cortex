import uuid

from app.api.v1.auth.dependencies import require_user
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.analytics import InvestmentScore
from app.infrastructure.db.models.auth import User
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/score/{property_id}")
async def get_investment_score(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    score = (
        db.query(InvestmentScore)
        .filter(InvestmentScore.property_id == property_id)
        .order_by(InvestmentScore.calculated_at.desc())
        .first()
    )

    if not score:
        return {
            "property_id": property_id,
            "score": None,
            "message": "Score not yet calculated. Queue analysis?",
        }

    return {
        "property_id": property_id,
        "score": score.score,
        "components": score.score_components,
        "recommendation": score.recommendation,
        "explanation": score.explanation,
    }


@router.get("/calculator")
async def investment_calculator(
    purchase_price: float = Query(...),
    monthly_rent: float | None = Query(None),
    annual_appreciation: float = Query(0.05),
    holding_period_years: int = Query(5),
    deposit_percentage: float = Query(0.10),
    interest_rate: float = Query(0.115),
    bond_term_years: int = Query(20),
    monthly_levies: float = Query(0),
    monthly_rates: float = Query(0),
    annual_insurance: float = Query(0),
    maintenance_percentage: float = Query(0.01),
):
    deposit = purchase_price * deposit_percentage
    bond_amount = purchase_price - deposit
    monthly_rate = interest_rate / 12
    num_payments = bond_term_years * 12
    monthly_bond = (
        bond_amount
        * (monthly_rate * (1 + monthly_rate) ** num_payments)
        / ((1 + monthly_rate) ** num_payments - 1)
    )

    monthly_costs = monthly_bond + monthly_levies + monthly_rates + (annual_insurance / 12)
    monthly_costs += purchase_price * maintenance_percentage / 12

    future_value = purchase_price * (1 + annual_appreciation) ** holding_period_years
    total_invested = deposit + (monthly_costs * holding_period_years * 12)
    total_return = future_value - bond_amount
    net_profit = total_return - total_invested
    roi = (net_profit / total_invested) * 100

    gross_yield = None
    net_yield = None
    cash_flow = None
    if monthly_rent:
        gross_yield = (monthly_rent * 12 / purchase_price) * 100
        net_yield = ((monthly_rent * 12) - (monthly_costs * 12)) / purchase_price * 100
        cash_flow = monthly_rent - monthly_costs

    return {
        "inputs": {
            "purchase_price": purchase_price,
            "monthly_rent": monthly_rent,
            "deposit": round(deposit, 2),
            "bond_amount": round(bond_amount, 2),
            "interest_rate": interest_rate,
        },
        "monthly": {
            "bond_payment": round(monthly_bond, 2),
            "levies": monthly_levies,
            "rates": monthly_rates,
            "insurance": round(annual_insurance / 12, 2),
            "maintenance": round(purchase_price * maintenance_percentage / 12, 2),
            "total_monthly_cost": round(monthly_costs, 2),
            "monthly_rent": monthly_rent,
            "monthly_cash_flow": round(cash_flow, 2) if cash_flow else None,
        },
        "returns": {
            "future_value": round(future_value, 2),
            "total_invested": round(total_invested, 2),
            "net_profit": round(net_profit, 2),
            "roi_percentage": round(roi, 2),
            "gross_rental_yield": round(gross_yield, 2) if gross_yield else None,
            "net_rental_yield": round(net_yield, 2) if net_yield else None,
        },
        "disclaimer": "This is a simplified calculator. Actual returns depend on many factors including interest rate changes, maintenance costs, vacancy periods, and market conditions.",
    }


@router.get("/recommendation")
async def get_market_recommendation(
    suburb_code: str = Query(...),
    budget: float = Query(...),
    db: Session = Depends(get_db),
):
    from app.infrastructure.db.models.geography import Suburb
    from app.infrastructure.db.models.property import Property, PropertySale
    from sqlalchemy import func

    suburb = db.query(Suburb).filter(Suburb.code == suburb_code).first()
    if not suburb:
        return {"error": "Suburb not found"}, 404

    avg_price = (
        db.query(func.avg(PropertySale.sale_price))
        .join(Property, PropertySale.property_id == Property.id)
        .filter(Property.suburb_code == suburb_code)
        .scalar()
    )

    if not avg_price:
        return {"suburb_code": suburb_code, "recommendation": "insufficient_data"}

    affordability_ratio = budget / float(avg_price)
    if affordability_ratio >= 1.2:
        recommendation = "buy"
    elif affordability_ratio >= 0.8:
        recommendation = "consider"
    else:
        recommendation = "wait"

    return {
        "suburb_code": suburb_code,
        "suburb_name": suburb.name,
        "avg_suburb_price": float(avg_price),
        "budget": budget,
        "affordability_ratio": round(affordability_ratio, 2),
        "recommendation": recommendation,
        "note": "Based on budget vs suburb average. Full recommendation requires property-level analysis.",
    }
