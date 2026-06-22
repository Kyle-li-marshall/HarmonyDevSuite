from fastapi import APIRouter, Depends
from models.models import Scenario
from services.scenario_service import ScenarioService

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


def get_scenario_service():
    from main import scenario_service
    return scenario_service


@router.get("", response_model=list[Scenario])
async def list_scenarios(service: ScenarioService = Depends(get_scenario_service)):
    return service.list_scenarios()


@router.get("/groups")
async def list_groups(service: ScenarioService = Depends(get_scenario_service)):
    return service.list_groups()


@router.get("/{scenario_id}", response_model=Scenario)
async def get_scenario(scenario_id: str, service: ScenarioService = Depends(get_scenario_service)):
    scenario = service.get_scenario(scenario_id)
    if not scenario:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Scenario {scenario_id} not found")
    return scenario