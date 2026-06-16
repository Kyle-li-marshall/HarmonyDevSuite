from fastapi import APIRouter, Depends
from models.models import CodingAgentType
from services.agent_status_service import AgentStatusService

router = APIRouter(prefix="/api/agents", tags=["agents"])

_agent_status_service = AgentStatusService()


@router.get("/status")
async def get_all_agent_status():
    results = await _agent_status_service.check_all()
    return [r.to_dict() for r in results]


@router.get("/status/{agent_type}")
async def get_agent_status(agent_type: CodingAgentType):
    result = await _agent_status_service.check_status(agent_type)
    return result.to_dict()


@router.post("/install/{agent_type}")
async def install_agent(agent_type: CodingAgentType):
    result = await _agent_status_service.install_agent(agent_type)
    return result.to_dict()


@router.post("/validate/{agent_type}")
async def validate_agent(agent_type: CodingAgentType):
    result = await _agent_status_service.check_status(agent_type)
    return result.to_dict()