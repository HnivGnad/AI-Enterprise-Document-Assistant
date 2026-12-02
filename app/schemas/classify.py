from pydantic import BaseModel, ConfigDict, Field


class ClassificationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(min_length=1, max_length=32_768)


class ClassificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int = Field(ge=0, le=5)
    category: str
    confidence: float = Field(ge=0, le=1)
    model_version: str
