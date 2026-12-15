from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Register(BaseModel):
    name: DisplayName
    email: EmailStr
    password: Password


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: Password


class ProfileUpdate(BaseModel):
    name: DisplayName
    language: Literal["en", "hi"]


class UserView(BaseModel):
    id: UUID
    email: str
    name: str
    language: Literal["en", "hi"]
    role: Literal["student", "admin"]


class SessionView(BaseModel):
    access_token: str
    user: UserView


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=128)
