
from typing import Literal
from pydantic import BaseModel, Field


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
    corrected_code: str | None = None

class VerifyRequest(BaseModel):
    language: str = "python"
    error_type: str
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

