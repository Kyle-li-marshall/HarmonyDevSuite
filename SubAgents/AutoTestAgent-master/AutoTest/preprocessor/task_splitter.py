"""任务拆分核心逻辑"""

import re
from typing import Optional, List

from AutoTest.config import AppConfig
from AutoTest.logger import logger
from AutoTest.models import TokenUsage
from AutoTest.apirec.client_factory import create_llm_client
from AutoTest.apirec.source import RecordingSource
from .models import TaskSplitResult, StepDefinition
from .prompt_loader import TASK_SPLITTER_PROMPT


class TaskSplitter:
    """任务拆分器"""
    
    def __init__(self, config: AppConfig):
        self.config = config
        self.client, _ = create_llm_client(
            config=config,
            source=RecordingSource.TASK_SPLITTER.value,
            sync=False,
            timeout=120,
            max_retries=2,
        )
    
    async def split_task(self, task: str) -> TaskSplitResult:
        """拆分任务为步骤序列"""
        logger.info(f"开始拆分任务: {task}")
        
        response = await self.client.chat.completions.create(
            model=self.config.unified_model_name,
            messages=[
                {"role": "system", "content": TASK_SPLITTER_PROMPT},
                {"role": "user", "content": f"请拆分以下任务：\n\n{task}"}
            ],
            temperature=0.0,
            top_p=0.1,
            max_tokens=4000,
            extra_body={
                "enable_thinking": False
            }
        )
        
        text = response.choices[0].message.content
        if not text:
            raise ValueError("模型返回空内容")
        
        logger.debug(f"模型返回:\n{text}")
        
        token_usage = None
        if response.usage:
            reasoning = 0
            cached = 0
            if response.usage.completion_tokens_details:
                reasoning = getattr(response.usage.completion_tokens_details, 'reasoning_tokens', 0) or 0
            if response.usage.prompt_tokens_details:
                cached = getattr(response.usage.prompt_tokens_details, 'cached_tokens', 0) or 0
            token_usage = TokenUsage(
                input_tokens=response.usage.prompt_tokens,
                output_tokens=response.usage.completion_tokens,
                total_tokens=response.usage.total_tokens,
                reasoning_tokens=reasoning,
                cached_tokens=cached,
            )
            logger.info(f"[Preprocess] Token Usage: Input={token_usage.input_tokens}, "
                        f"Output={token_usage.output_tokens}, Total={token_usage.total_tokens}, "
                        f"Reasoning={token_usage.reasoning_tokens}, Cached={token_usage.cached_tokens}")
        
        try:
            steps = self._parse_steps(text)
            result = TaskSplitResult(
                original_task=task,
                steps=steps,
                token_usage=token_usage
            )
            return result
        except Exception as e:
            logger.error(f"解析失败: {e}\n原始输出:\n{text}")
            raise ValueError(f"解析模型返回内容失败: {e}")
    
    def _parse_steps(self, text: str) -> List[StepDefinition]:
        """解析步骤列表"""
        steps = []
        
        pattern = r"(\d+)\.\s+(.+?)\(预期结果:(.+)\)"
        matches = re.findall(pattern, text)
        
        for step_id, description, expected in matches:
            step = StepDefinition(
                step_id=int(step_id),
                description=description.strip(),
                expected_result=expected.strip()
            )
            steps.append(step)
        
        if not steps:
            raise ValueError("未找到有效的步骤格式")
        
        return steps


async def split_task_async(task: str, config: Optional[AppConfig] = None) -> TaskSplitResult:
    """异步拆分任务"""
    if config is None:
        from AutoTest.config import config_manager
        config_manager.load_file_config()
        config = config_manager.get_effective_config()
    
    splitter = TaskSplitter(config)
    return await splitter.split_task(task)