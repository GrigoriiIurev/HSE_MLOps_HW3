from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class MessageRequest(APIModel):
    query: str = Field(
        min_length=1,
        max_length=10000,
    )


class ConfirmationRequest(APIModel):
    confirmation_id: str = Field(
        min_length=1,
        max_length=100,
    )

    payload_hash: str = Field(
        pattern=r"^[a-f0-9]{64}$",
    )


class MemoryRequest(APIModel):
    content: str = Field(
        min_length=1,
        max_length=2000,
    )


class MemorySearchRequest(APIModel):
    query: str = Field(
        min_length=1,
        max_length=2000,
    )

    top_k: int = Field(
        default=3,
        ge=1,
        le=20,
    )