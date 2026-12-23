from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DietLiteral = Literal["veg", "jain", "egg", "nonveg"]


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    diet: DietLiteral = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    budget: int | None = Field(default=None, ge=1)
    default_address: str | None = Field(default=None, max_length=255)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    """Exact required evaluation token contract."""

    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: int | None = Field(default=None, ge=1)


class EvalTokenResponse(BaseModel):
    token: str


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None
    name: str
    diet: str
    allergens: list[str]
    city: str
    budget: int | None
    default_address: str | None
    lat: float | None
    lng: float | None
    is_eval_user: bool
    created_at: datetime


class UpdateProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: DietLiteral | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=2, max_length=64)
    budget: int | None = Field(default=None, ge=1)
    default_address: str | None = Field(default=None, max_length=255)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class AuthResponse(BaseModel):
    token: str
    user: UserProfileResponse
