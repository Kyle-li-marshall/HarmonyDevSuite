"""Test API recording functionality."""

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from AutoTest.apirec.recorder import APIRecorder
from AutoTest.apirec.source import RecordingSource


async def test_api_recorder():
    """Test basic API recording functionality."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test_api_records.db")
        recorder = APIRecorder(db_path, max_records=100)
        
        # Test async recording
        record_id = await recorder.record(
            source=RecordingSource.SINGLE_AGENT.value,
            model="test-model",
            request_params={"messages": [{"role": "user", "content": "test"}]},
            response_data={"choices": [{"message": {"content": "response"}}]},
            duration_ms=100,
            is_stream=False,
            prompt_tokens=10,
            completion_tokens=20,
            total_tokens=30,
        )
        
        assert record_id is not None
        print(f"✓ Async recording works, record_id={record_id}")
        
        # Test query
        records = await recorder.get_records(source=RecordingSource.SINGLE_AGENT.value)
        assert len(records) == 1
        assert records[0]["model"] == "test-model"
        assert records[0]["prompt_tokens"] == 10
        print(f"✓ Query works, found {len(records)} record(s)")
        
        # Test sync recording
        record_id_sync = recorder.record_sync(
            source=RecordingSource.SCRIPT_CONVERTOR.value,
            model="test-model-sync",
            request_params={"messages": [{"role": "user", "content": "sync test"}]},
            response_data={"choices": [{"message": {"content": "sync response"}}]},
            duration_ms=50,
            is_stream=False,
        )
        
        assert record_id_sync is not None
        print(f"✓ Sync recording works, record_id={record_id_sync}")
        
        # Test max_records cleanup
        for i in range(110):
            await recorder.record(
                source=RecordingSource.SINGLE_AGENT.value,
                model=f"model-{i}",
                request_params={"test": i},
                response_data={"result": i},
                duration_ms=10,
                is_stream=False,
            )
        
        records = await recorder.get_records(limit=200)
        assert len(records) <= 100
        print(f"✓ Max records cleanup works, {len(records)} records remain")
        
        print("\n✅ All API recorder tests passed!")


if __name__ == "__main__":
    asyncio.run(test_api_recorder())
