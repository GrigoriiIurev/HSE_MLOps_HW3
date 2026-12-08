from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from hw3.service.schemas import TicketCreate


class ToolArguments(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
    )


class SearchKnowledgeArgs(ToolArguments):
    query: str = Field(min_length=1, max_length=2000)


class GetAccountArgs(ToolArguments):
    pass


class GetServiceStatusArgs(ToolArguments):
    service_id: Literal["upload", "auth", "search"]


class GetTicketArgs(ToolArguments):
    ticket_id: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9-]+$",
    )


TOOL_SCHEMAS = {
    "search_knowledge": SearchKnowledgeArgs,
    "get_account": GetAccountArgs,
    "get_service_status": GetServiceStatusArgs,
    "get_ticket": GetTicketArgs,
    "create_ticket": TicketCreate,
}