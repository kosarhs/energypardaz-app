from sqlalchemy import select
from sqlalchemy.orm import Session
from app.modules.bills.reference_models import ReferenceCustomer

def find_reference_bill(db: Session, subscription_id: str) -> dict | None:
    row = db.scalar(
        select(ReferenceCustomer)
        .where(ReferenceCustomer.subscription_id == subscription_id)
        .limit(1)
    )
    if not row:
        return None
    return {
        "customer_name": row.customer_name,
        "subscription_id": row.subscription_id,
        "contractual_power": row.contractual_power,
        "tariff": row.tariff,
        "grid_owner": row.grid_owner,
    }
