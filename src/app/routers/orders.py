"""Pedidos do cliente autenticado, na API principal."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from src.app.auth import get_current_user
from src.app.database import get_session
from src.app.models import Order, OrderCreate, OrderRead, User

router = APIRouter(prefix="/orders", tags=["Pedidos"])


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    order = Order(user_id=current_user.id, **payload.model_dump())
    session.add(order)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Você já cadastrou um pedido com essa referência",
        ) from exc
    session.refresh(order)
    return order


@router.get("", response_model=list[OrderRead])
def list_orders(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(
        select(Order)
        .where(Order.user_id == current_user.id)
        .order_by(Order.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()


@router.get("/{reference}", response_model=OrderRead)
def get_order(
    reference: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Pedido inexistente ou de outra pessoa responde igualmente 404."""
    order = session.exec(
        select(Order).where(
            Order.reference == reference, Order.user_id == current_user.id
        )
    ).first()
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido não encontrado"
        )
    return order
