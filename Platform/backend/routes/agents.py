from fastapi import APIRouter, Depends
from models.models import CodingAgentType
from services.agent_status_service import AgentStatusService
from application import get_agent_status_service

router = APIRouter(prefix="/api/agents", tags=["agents"])

@router.get("/status")
async def get_all_agent_status(
    service: AgentStatusService = Depends(get_agent_status_service),
):
    results = await service.check_all()
    return [r.to_dict() for r in results]


@router.get("/status/{agent_type}")
async def get_agent_status(
    agent_type: CodingAgentType,
    service: AgentStatusService = Depends(get_agent_status_service),
):
    result = await service.check_status(agent_type)
    return result.to_dict()


@router.post("/install/{agent_type}")
async def install_agent(
    agent_type: CodingAgentType,
    service: AgentStatusService = Depends(get_agent_status_service),
):
    result = await service.install_agent(agent_type)
    return result.to_dict()


@router.post("/validate/{agent_type}")
async def validate_agent(
    agent_type: CodingAgentType,
    service: AgentStatusService = Depends(get_agent_status_service),
):
    result = await service.check_status(agent_type)
    return result.to_dict()
