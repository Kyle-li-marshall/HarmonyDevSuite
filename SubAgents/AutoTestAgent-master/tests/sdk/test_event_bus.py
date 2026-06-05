"""
EventBus 功能测试
"""
import asyncio
import pytest
from AutoTest.sdk.events import EventBus, ProgressEvent, ProgressEventType
from AutoTest.reporter import ReportGenerator, ReportEvent, EventType


class TestEventBus:
    """EventBus 基础测试"""
    
    @pytest.mark.asyncio
    async def test_emit_and_receive(self):
        """测试事件发送和接收"""
        bus = EventBus()
        
        event = ProgressEvent(
            type=ProgressEventType.THINKING,
            step=1,
            data={"content": "test thinking"}
        )
        
        await bus.emit(event)
        await bus.close()
        
        received = []
        async for e in bus:
            received.append(e)
        
        assert len(received) == 1
        assert received[0].type == ProgressEventType.THINKING
        assert received[0].step == 1
        assert received[0].data["content"] == "test thinking"
    
    @pytest.mark.asyncio
    async def test_multiple_events(self):
        """测试多个事件"""
        bus = EventBus()
        
        await bus.emit(ProgressEvent(type=ProgressEventType.TASK_START, step=0))
        await bus.emit(ProgressEvent(type=ProgressEventType.THINKING, step=1))
        await bus.emit(ProgressEvent(type=ProgressEventType.TOOL_CALL, step=2))
        await bus.emit(ProgressEvent(type=ProgressEventType.TASK_COMPLETE, step=3))
        await bus.close()
        
        received = []
        async for e in bus:
            received.append(e)
        
        assert len(received) == 4
        assert received[0].type == ProgressEventType.TASK_START
        assert received[3].type == ProgressEventType.TASK_COMPLETE


class TestReportGeneratorEventForwarding:
    """ReportGenerator 事件转发测试"""
    
    def test_event_listener_setup(self):
        """测试事件监听器设置"""
        rg = ReportGenerator()
        assert hasattr(rg, 'event_listener')
        assert rg.event_listener is None
        
        called = []
        def listener(event):
            called.append(event)
        
        rg.event_listener = listener
        
        test_event = ReportEvent(
            event_type=EventType.PLANNER_THINKING,
            content="test",
            step_number=1
        )
        
        rg.add_event(test_event)
        
        assert len(called) == 1
        assert called[0].event_type == EventType.PLANNER_THINKING
    
    def test_event_forwarding_to_bus(self):
        """测试 ReportGenerator 事件转发到 EventBus"""
        rg = ReportGenerator()
        bus = EventBus()
        
        def forward_event(event: ReportEvent):
            progress_event = ProgressEvent(
                type=ProgressEventType.THINKING,
                step=event.step_number or 0,
                data={"content": event.content}
            )
            bus.emit_nowait(progress_event)
        
        rg.event_listener = forward_event
        
        rg.add_event(ReportEvent(
            event_type=EventType.PLANNER_THINKING,
            content="thinking content",
            step_number=5
        ))
        
        # 验证事件被转发到 bus
        assert not bus._queue.empty()
        event = bus._queue.get_nowait()
        assert event.type == ProgressEventType.THINKING
        assert event.step == 5
        assert event.data["content"] == "thinking content"
