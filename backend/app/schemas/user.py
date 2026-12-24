# backend/app/schemas/user.py
from pydantic import BaseModel, EmailStr
from typing import Optional


class UserRegister(BaseModel):
    email: EmailStr
    password: str
    organization_name: str
    # D15B: phone is optional now — email is the verification channel.
    phone: Optional[str] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


# ─── OTP (Sprint 6.2 #6) ───

class OtpVerifyRequest(BaseModel):
    code: str


class OtpResendRequest(BaseModel):
    # Optional: allow correcting the destination number on resend. When omitted,
    # the number captured at registration is reused.
    phone: Optional[str] = None
