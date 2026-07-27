from __future__ import annotations

import sys
import time
import unittest

from models.models import CodingAgentType
from services.agent_status_service import AgentStatusInfo, AgentStatusService
from services.task_runtime_registry import TaskRuntimeRegistry
from utils.task_supervisor import TaskSupervisor


class _FakeAgentStatusService(AgentStatusService):
    def __init__(self, supervisor: TaskSupervisor) -> None:
        super().__init__(supervisor)
        self.refresh_calls = 0

    async def _fast_check_opencode(self) -> AgentStatusInfo:
        self.refresh_calls += 1
        return AgentStatusInfo(CodingAgentType.OPENCODE, True, True)

    async def _fast_check_jiuwenswarm(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.JIUWENSWARM, False, False)

    async def _fast_check_deveco_coder(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.DEVECO_CODER, False, False)


class AgentStatusServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_instances_do_not_share_cache_or_refresh_state(self):
        first = _FakeAgentStatusService(TaskSupervisor(TaskRuntimeRegistry()))
        second = _FakeAgentStatusService(TaskSupervisor(TaskRuntimeRegistry()))

        await first.check_all()

        self.assertEqual(1, first.refresh_calls)
        self.assertEqual({}, second._cache)
        await second.check_all()
        self.assertEqual(1, second.refresh_calls)

    async def test_stale_refresh_and_process_are_supervised(self):
        supervisor = TaskSupervisor(TaskRuntimeRegistry())
        service = _FakeAgentStatusService(supervisor)
        initial = await service.check_all()
        service._cache["all"] = (
            [value.to_dict() for value in initial],
            time.time() - service._CACHE_TTL - 1,
        )

        returned = await service.check_all()
        self.assertEqual(3, len(returned))
        await supervisor.wait(service._SUPERVISOR_TASK_ID, timeout=2)
        self.assertEqual(2, service.refresh_calls)

        returncode, stdout, _ = await service._run_command(
            sys.executable,
            "-c",
            "print('ready')",
            timeout=2,
        )
        self.assertEqual(0, returncode)
        self.assertEqual(b"ready\n", stdout)
        self.assertEqual(
            [],
            supervisor.list_managed(service._SUPERVISOR_TASK_ID),
        )


if __name__ == "__main__":
    unittest.main()
