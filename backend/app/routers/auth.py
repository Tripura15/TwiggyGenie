from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.db.database import get_db
from backend.app.db.models import User, new_uuid
from backend.app.deps import get_current_user
from backend.app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    SignupRequest,
    UpdateProfileRequest,
    UserProfileResponse,
)
from backend.app.services.constraints import normalize_allergens, normalize_diet
from backend.app.services.eta import default_coords_for_city
from backend.app.services.security import create_access_token, hash_password, verify_password

router = APIRouter(tags=["auth"])


@router.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    lat, lng = (
        (payload.lat, payload.lng)
        if payload.lat is not None and payload.lng is not None
        else default_coords_for_city(payload.city)
    )
    user = User(
        email=email_norm,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        city=payload.city.strip(),
        budget=payload.budget,
        default_address=payload.default_address.strip() if payload.default_address else None,
        lat=lat,
        lng=lng,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, extra_claims={"is_eval": False})
    return AuthResponse(token=token, user=UserProfileResponse.model_validate(user))


@router.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user.id, extra_claims={"is_eval": bool(user.is_eval_user)})
    return AuthResponse(token=token, user=UserProfileResponse.model_validate(user))


@router.get("/api/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.patch("/api/auth/me", response_model=UserProfileResponse)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.diet is not None:
        current_user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        current_user.allergens = normalize_allergens(payload.allergens)
    if payload.city is not None:
        current_user.city = payload.city.strip()
        if payload.lat is None and payload.lng is None:
            current_user.lat, current_user.lng = default_coords_for_city(current_user.city)
    if payload.budget is not None:
        current_user.budget = payload.budget
    if payload.default_address is not None:
        current_user.default_address = payload.default_address.strip() or None
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng

    db.commit()
    db.refresh(current_user)
    return UserProfileResponse.model_validate(current_user)


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """Create a fresh isolated eval user and return a signed bearer token."""
    user_id = new_uuid()
    city = payload.city.strip() or "Bengaluru"
    lat, lng = default_coords_for_city(city)
    eval_user = User(
        id=user_id,
        email=None,
        name=f"Eval User {user_id[:8]}",
        password_hash=None,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        city=city,
        budget=payload.budget,
        default_address=f"{city} Evaluation Address",
        lat=lat,
        lng=lng,
        is_eval_user=True,
    )
    db.add(eval_user)
    db.commit()

    token = create_access_token(
        eval_user.id,
        extra_claims={"is_eval": True, "jti": new_uuid()},
    )
    return EvalTokenResponse(token=token)
