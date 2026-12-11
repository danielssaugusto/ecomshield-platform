"""Order endpoints scoped to the authenticated customer."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ecomshield.db.database import get_db
from ecomshield.db.models import Order, User
from ecomshield.routers.auth import get_current_user
from ecomshield.schemas import OrderCreate, OrderRead

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    if db.query(Order).filter(Order.reference == payload.reference).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Referência de pedido já cadastrada")
    order = Order(user_id=current_user.id, reference=payload.reference, description=payload.description)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("", response_model=list[OrderRead])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Order]:
    """Return all orders owned by the authenticated caller."""
    return (
        db.query(Order)
        .filter(Order.user_id == current_user.id)
        .order_by(Order.id.desc())
        .all()
    )


@router.get("/{reference}", response_model=OrderRead)
def get_order(
    reference: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """Return only the caller's order; an unknown or foreign reference is 404."""
    order = db.query(Order).filter(Order.reference == reference, Order.user_id == current_user.id).first()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pedido não encontrado")
    return order
