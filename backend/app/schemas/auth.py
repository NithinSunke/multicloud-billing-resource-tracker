from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_email: EmailStr


class UserResponse(BaseModel):
    user_id: int
    email: EmailStr
    full_name: str
    is_active: str


class RegistrationResponse(BaseModel):
    message: str
    user: UserResponse
