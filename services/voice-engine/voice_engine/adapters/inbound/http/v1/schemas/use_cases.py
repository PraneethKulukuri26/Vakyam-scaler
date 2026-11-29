"""Pydantic HTTP v1 schemas for registered voice use cases."""

from pydantic import BaseModel

from voice_engine.use_cases.base import UseCaseDescriptor


class PublicUseCaseDescriptor(BaseModel):
    """Public metadata describing an available voice use case."""

    id: str
    name: str
    description: str
    enabled: bool
    supports_incremental_updates: bool
    intelligence_ready: bool

    @classmethod
    def from_descriptor(cls, desc: UseCaseDescriptor) -> "PublicUseCaseDescriptor":
        """Map UseCaseDescriptor dataclass to public JSON."""
        return cls(
            id=desc.id.value,
            name=desc.name,
            description=desc.description,
            enabled=desc.enabled,
            supports_incremental_updates=desc.supports_incremental_updates,
            intelligence_ready=desc.intelligence_ready,
        )


class UseCasesListResponse(BaseModel):
    """Registered voice use cases returned by GET /api/v1/use-cases."""

    success: bool = True
    use_cases: list[PublicUseCaseDescriptor]
