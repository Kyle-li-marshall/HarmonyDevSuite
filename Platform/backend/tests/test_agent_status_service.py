from __future__ import annotations

import sys
import time
import unittest
from unittest.mock import AsyncMock, patch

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

    async def _fast_check_copilot(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.COPILOT, False, False)

    async def _fast_check_dsh(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.DSH, False, False)

    async def _fast_check_jiuwenswarm(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.JIUWENSWARM, False, False)

    async def _fast_check_deveco_coder(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.DEVECO_CODER, False, False)


class _InstallCaptureService(_FakeAgentStatusService):
    def __init__(self, supervisor: TaskSupervisor) -> None:
        super().__init__(supervisor)
        self.install_commands: list[tuple[str, ...]] = []

    async def _run_install_command(
        self,
        *command: str,
        timeout: float,
    ) -> tuple[int, bytes]:
        self.install_commands.append(command)
        return 0, b"installed"

    async def _fast_check_deveco_coder(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.DEVECO_CODER, True, True)

    async def _fast_check_copilot(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.COPILOT, True, True)

    async def _fast_check_dsh(self) -> AgentStatusInfo:
        return AgentStatusInfo(CodingAgentType.DSH, True, True)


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
        self.assertEqual(5, len(returned))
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

    async def test_targeted_validation_bypasses_cached_preinstall_status(self):
        service = _FakeAgentStatusService(TaskSupervisor(TaskRuntimeRegistry()))
        service._cache["all"] = (
            [
                AgentStatusInfo(
                    CodingAgentType.OPENCODE,
                    False,
                    False,
                ).to_dict(),
            ],
            time.time(),
        )

        status = await service.check_status(CodingAgentType.OPENCODE)

        self.assertTrue(status.ready)
        self.assertNotIn("all", service._cache)

    async def test_install_uses_current_opencode_package_and_file_backed_runner(self):
        service = _InstallCaptureService(
            TaskSupervisor(TaskRuntimeRegistry())
        )
        with patch(
            "services.agent_status_service.shutil.which",
            return_value="/usr/local/bin/npm",
        ):
            status = await service.install_agent(CodingAgentType.OPENCODE)

        self.assertTrue(status.ready)
        self.assertEqual(1, len(service.install_commands))
        self.assertIn("opencode-ai", service.install_commands[0])
        self.assertNotIn("opencode", service.install_commands[0])

    async def test_copilot_status_checks_the_installed_cli(self):
        service = AgentStatusService(TaskSupervisor(TaskRuntimeRegistry()))
        with (
            patch(
                "services.agent_status_service.shutil.which",
                return_value="/usr/local/bin/copilot",
            ),
            patch.object(
                service,
                "_run_command",
                new=AsyncMock(
                    return_value=(0, b"GitHub Copilot CLI 1.0.0", b"")
                ),
            ),
        ):
            status = await service.check_status(CodingAgentType.COPILOT)

        self.assertTrue(status.installed)
        self.assertTrue(status.ready)
        self.assertEqual("GitHub Copilot CLI 1.0.0", status.version)

    async def test_dsh_status_reports_nonzero_version_probe(self):
        service = AgentStatusService(TaskSupervisor(TaskRuntimeRegistry()))
        with (
            patch("services.agent_status_service.shutil.which", return_value="/bin/dsh"),
            patch.object(service, "_run_command", new=AsyncMock(return_value=(1, b"", b"bad runtime"))),
        ):
            status = await service.check_status(CodingAgentType.DSH)
        self.assertTrue(status.installed)
        self.assertFalse(status.ready)
        self.assertEqual("bad runtime", status.error)

    async def test_dsh_install_uses_official_package(self):
        service = _InstallCaptureService(TaskSupervisor(TaskRuntimeRegistry()))
        with patch("services.agent_status_service.shutil.which", return_value="/bin/npm"):
            status = await service.install_agent(CodingAgentType.DSH)
        self.assertTrue(status.ready)
        self.assertIn("@deepseek-ai/dsh", service.install_commands[0])

    async def test_copilot_install_uses_the_official_npm_package(self):
        service = _InstallCaptureService(
            TaskSupervisor(TaskRuntimeRegistry())
        )
        with patch(
            "services.agent_status_service.shutil.which",
            return_value="/usr/local/bin/npm",
        ):
            status = await service.install_agent(CodingAgentType.COPILOT)

        self.assertTrue(status.ready)
        self.assertEqual(1, len(service.install_commands))
        self.assertIn("@github/copilot", service.install_commands[0])
        self.assertIn("--no-audit", service.install_commands[0])
        self.assertIn("--no-fund", service.install_commands[0])

    async def test_deveco_install_uses_noninteractive_npm_flags(self):
        service = _InstallCaptureService(
            TaskSupervisor(TaskRuntimeRegistry())
        )
        with patch(
            "services.agent_status_service.shutil.which",
            return_value="/usr/local/bin/npm",
        ):
            status = await service.install_agent(
                CodingAgentType.DEVECO_CODER
            )

        self.assertTrue(status.ready)
        command = service.install_commands[0]
        self.assertIn("@deveco/deveco-code", command)
        self.assertIn("--no-audit", command)
        self.assertIn("--no-fund", command)

    async def test_install_runner_captures_output_and_releases_supervision(self):
        supervisor = TaskSupervisor(TaskRuntimeRegistry())
        service = AgentStatusService(supervisor)

        returncode, output = await service._run_install_command(
            sys.executable,
            "-c",
            "print('installed')",
            timeout=2,
        )

        self.assertEqual(0, returncode)
        self.assertEqual(b"installed\n", output)
        self.assertEqual(
            [],
            supervisor.list_managed(service._SUPERVISOR_TASK_ID),
        )


if __name__ == "__main__":
    unittest.main()
