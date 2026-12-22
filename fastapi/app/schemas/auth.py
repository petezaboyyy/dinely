from pydantic import BaseModel, Field

from app.enums import StaffRole
from typing import Optional


class UserResponse(BaseModel):
    """
    Response model for user profile information.
    """
    name: str = Field(..., description="Full name of the user", example="John Doe")
    email: str = Field(..., description="Email address of the user", example="john@example.com")
    avatar_url: Optional[str] = Field(None, description="URL to the user's avatar image", example="https://lh3.googleusercontent.com/...")

    class Config:
        from_attributes = True


class Token(BaseModel):
    """
    Response model for JWT access token.
    """
    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field("bearer", description="Token type, usually 'bearer'")


class Message(BaseModel):
    """
    Generic message response.
    """
    message: str = Field(..., description="Informational message", example="Operation successful")


class StandardLogin(BaseModel):
    # This is the unauthenticated login route, so every field here is attacker
    # supplied. Unbounded, the password alone is a way to make the server spend
    # bcrypt time on megabytes of input; bcrypt reads at most 72 bytes anyway.
    # The role was a free-form string, checked only against the account's own
    # role, so it could never escalate, but it has an enum and should use it.
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)
    store_id: int | None = Field(default=None, gt=0)
    role: StaffRole | None = None


class CustomerQRLogin(BaseModel):
    # The printed table token. It travels in the body, not the URL path, so
    # the platform request log never records it. generate_qr_token makes 43
    # characters; the bound only keeps junk out.
    qr_token: str = Field(min_length=1, max_length=128)
    # The diner types this and it is stored on the customers row and copied
    # onto the order, so it needs the same bound every other free-text field
    # has.
    name: str = Field(min_length=1, max_length=100)
    # Required only when joining a table that is already occupied.
    join_code: str | None = Field(default=None, max_length=16)