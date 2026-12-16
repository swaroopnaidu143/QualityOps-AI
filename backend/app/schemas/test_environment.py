"""Validated environment metadata schema."""

import uuid
from datetime import datetime
from ipaddress import ip_address

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

from backend.app.models.test_environment import EnvironmentType


class TestEnvironmentCreate(BaseModel):
    project_id: uuid.UUID
    name: str = Field(min_length=2, max_length=100)
    environment_type: EnvironmentType
    base_url: AnyHttpUrl
    is_active: bool = True

    @field_validator("base_url")
    @classmethod
    def restrict_to_controlled_hosts(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        host = value.host.lower().rstrip(".")
        if value.username or value.password:
            raise ValueError("Environment URLs cannot include credentials")
        if host in {"localhost", "testserver"} or host.endswith(
            (".localhost", ".test", ".internal")
        ):
            return value
        try:
            address = ip_address(host)
        except ValueError as exc:
            raise ValueError(
                "Environment host must be local, private, or an approved test domain"
            ) from exc
        if not address.is_private or address.is_link_local:
            raise ValueError("Environment IP must belong to a private controlled network")
        return value


class TestEnvironmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    environment_type: EnvironmentType
    base_url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
