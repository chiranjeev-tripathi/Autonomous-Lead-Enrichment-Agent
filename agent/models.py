"""Pydantic schemas. Strict mode needs every field required and no extra keys."""
from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Leader(Strict):
    name: str
    role: str
    linkedin_url: str | None


class Extraction(Strict):
    company_overview: str
    target_audience: str
    contact_emails: list[str]
    leadership: list[Leader]
