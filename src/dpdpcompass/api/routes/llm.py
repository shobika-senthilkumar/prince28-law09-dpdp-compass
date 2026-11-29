from fastapi import APIRouter, Depends

from dpdpcompass.api.deps import get_llm_gateway
from dpdpcompass.llm.gateway import LLMGateway

router = APIRouter(prefix="/v1/llm", tags=["llm"])

GATEWAY_DEP = Depends(get_llm_gateway)


@router.get("/status")
async def llm_status(
    gateway: LLMGateway = GATEWAY_DEP,
) -> dict:
    """Return the configured LLM providers and circuit-breaker state."""
    return {
        "providers": [
            {
                "provider": provider.name,
                "model": provider.model,
                "circuit": gateway.circuits[provider.name].state,
            }
            for provider in gateway.providers
        ]
    }
