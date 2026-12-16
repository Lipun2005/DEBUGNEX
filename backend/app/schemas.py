
import re
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class AnalyzeRequest(BaseModel):
    content: str = Field(min_length=3, max_length=50000)
    language: str = "auto"
    project_name: str = "Untitled project"
    input_type: str = "auto"


class AnalysisResponse(BaseModel):
    id: int
    language: str
    error_type: str
    severity: str
    root_cause: str
    explanation: str
    suggested_fix: str
    corrected_code: str | None = None
    confidence: int
    engine: str
    error_line: int | None = None
    file_path: str | None = None
    source_context: str | None = None
    location_confidence: int = 0
    prevention_tips: list[str]


class TestGenerationRequest(BaseModel):
    language: str = "python"
    error_type: str = "Unknown error"
    original_code: str | None = None
    corrected_code: str | None = None

class VerifyRequest(BaseModel):
    language: str = "python"
    error_type: str
    original_code: str | None = None
    corrected_code: str | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation: list[ChatMessage] = Field(
        default_factory=list,
        max_length=20
    )
    analysis_context: dict | None = None
    conversation_id: int | None = None

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not re.search(r"[a-z]", value) or not re.search(r"[A-Z]", value) or not re.search(r"\\d", value):
            raise ValueError("Password must include uppercase, lowercase, and a number.")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)



class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    otp: str = Field(pattern=r"^\d{6}$")
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, value: str) -> str:
        if not re.search(r"[a-z]", value) or not re.search(r"[A-Z]", value) or not re.search(r"\\d", value):
            raise ValueError("Password must include uppercase, lowercase, and a number.")
        return value
