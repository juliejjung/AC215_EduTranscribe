
from pydantic import BaseModel, Field


class UncertainSpan(BaseModel):
    text: str = Field(
        description="Text that is difficult to recognize"
    )
    reason: str = Field(
        description="Reason for uncertainty"
    )


class OCRResult(BaseModel):
    verbatim: str = Field(
        description="Exact transcription preserving original spelling"
    )
    adult_readable: str = Field(
        description="Interpretation with standard spelling"
    )
    description: str = Field(
        description="Brief description of the handwritten response"
    )
    uncertain_spans: list[UncertainSpan] = Field(
        description="Ambiguous words or characters"
    )
    notes: list[str] = Field(
        description="Additional observations"
    )
    needs_review: bool = Field(
        description="Whether human review is recommended"
    )
