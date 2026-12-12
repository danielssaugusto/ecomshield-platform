from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, select

from src.app.auth import get_current_user
from src.app.database import get_session
from src.app.models import Review, ReviewCreate, ReviewRead, User, UserRole

router = APIRouter(prefix="/reviews", tags=["Reviews"])


@router.post("/", response_model=ReviewRead, status_code=status.HTTP_201_CREATED)
def create_review(
    review_data: ReviewCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    review = Review(
        user_id=current_user.id,
        **review_data.model_dump(),
    )

    session.add(review)
    session.commit()
    session.refresh(review)

    return review


@router.get("/", response_model=list[ReviewRead])
def list_reviews(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == UserRole.admin:
        query = select(Review)
    else:
        query = select(Review).where(Review.user_id == current_user.id)

    reviews = session.exec(
        query.offset(skip).limit(limit)
    ).all()
    return reviews


@router.get("/{review_id}", response_model=ReviewRead)
def get_review(
    review_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    review = session.get(Review, review_id)

    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review não encontrada",
        )

    if current_user.role != UserRole.admin and review.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sem permissão para acessar esta review",
        )

    return review
