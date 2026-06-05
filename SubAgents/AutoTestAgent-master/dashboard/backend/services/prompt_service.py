"""
提示词管理服务

支持多个提示词的 CRUD 操作，每个分类可设置一个默认提示词。
使用 markdown 文件存储，每个提示词一个独立文件。
"""

import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from logger import logger
from constants import RESOURCES_PROMPTS_DIR
from models.prompt_models import AnalysisPrompt, CreatePromptRequest, UpdatePromptRequest


class PromptService:

    def __init__(self):
        self.prompts_dir: Path = RESOURCES_PROMPTS_DIR
        self.prompts_dir.mkdir(parents=True, exist_ok=True)

    def _parse_markdown(self, file_path: Path) -> Optional[AnalysisPrompt]:
        """解析 markdown 文件为 AnalysisPrompt 对象"""
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning(f"读取提示词文件失败 {file_path}: {e}")
            return None

        # 解析元数据
        metadata = {}
        lines = content.split("\n")
        i = 0

        # 跳过标题行
        if lines and lines[0].startswith("# "):
            metadata["name"] = lines[0][2:].strip()
            i = 1

        # 解析元数据块
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("> "):
                meta_line = line[2:]
                if ":" in meta_line:
                    key, value = meta_line.split(":", 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if key == "分类":
                        metadata["category"] = value
                    elif key == "是否默认":
                        metadata["is_default"] = value.lower() == "true"
                    elif key == "创建时间":
                        metadata["created_at"] = value
                    elif key == "更新时间":
                        metadata["updated_at"] = value
                i += 1
            elif line == "":
                i += 1
            else:
                break

        # 解析内容部分
        content_lines = []
        in_content = False
        for line in lines[i:]:
            if line.startswith("## 提示词内容"):
                in_content = True
                continue
            if in_content:
                content_lines.append(line)

        prompt_content = "\n".join(content_lines).strip()

        # 构建 AnalysisPrompt 对象
        prompt_id = file_path.stem
        return AnalysisPrompt(
            id=prompt_id,
            name=metadata.get("name", ""),
            category=metadata.get("category", "case"),
            content=prompt_content,
            is_default=metadata.get("is_default", False),
            created_at=metadata.get("created_at", ""),
            updated_at=metadata.get("updated_at", ""),
        )

    def _write_markdown(self, prompt: AnalysisPrompt):
        """将 AnalysisPrompt 对象写入 markdown 文件"""
        file_path = self.prompts_dir / f"{prompt.id}.md"

        content = f"""# {prompt.name}

> 分类: {prompt.category}
> 是否默认: {str(prompt.is_default).lower()}
> 创建时间: {prompt.created_at}
> 更新时间: {prompt.updated_at}

## 提示词内容

{prompt.content}
"""

        file_path.write_text(content, encoding="utf-8")
        logger.info(f"提示词已保存: {prompt.name} ({prompt.id})")

    def _delete_file(self, prompt_id: str):
        """删除提示词文件"""
        file_path = self.prompts_dir / f"{prompt_id}.md"
        if file_path.exists():
            file_path.unlink()

    def list(self, category: Optional[str] = None) -> list[AnalysisPrompt]:
        prompts = []
        for file_path in self.prompts_dir.glob("*.md"):
            prompt = self._parse_markdown(file_path)
            if prompt:
                if category is None or prompt.category == category:
                    prompts.append(prompt)
        return prompts

    def get(self, prompt_id: str) -> Optional[AnalysisPrompt]:
        file_path = self.prompts_dir / f"{prompt_id}.md"
        if not file_path.exists():
            return None
        return self._parse_markdown(file_path)

    def create(self, request: CreatePromptRequest) -> AnalysisPrompt:
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        prompt_id = f"{timestamp}_{secrets.token_hex(2)}_{request.category}"
        while (self.prompts_dir / f"{prompt_id}.md").exists():
            prompt_id = f"{timestamp}_{secrets.token_hex(2)}_{request.category}"
        
        prompt = AnalysisPrompt(
            id=prompt_id,
            name=request.name,
            category=request.category,
            content=request.content,
            is_default=request.is_default,
            created_at=now_iso,
            updated_at=now_iso,
        )

        if request.is_default:
            self._clear_default(request.category)

        self._write_markdown(prompt)
        logger.info(f"提示词创建成功: id={prompt_id}, name={request.name}, category={request.category}, is_default={request.is_default}, content_length={len(request.content)}")
        return prompt

    def update(self, prompt_id: str, request: UpdatePromptRequest) -> Optional[AnalysisPrompt]:
        prompt = self.get(prompt_id)
        if not prompt:
            logger.warning(f"更新提示词失败，不存在: {prompt_id}")
            return None

        changes = []
        if request.name is not None:
            changes.append(f"name: {prompt.name}->{request.name}")
            prompt.name = request.name
        if request.category is not None:
            changes.append(f"category: {prompt.category}->{request.category}")
            prompt.category = request.category
        if request.content is not None:
            changes.append(f"content_length: {len(prompt.content)}->{len(request.content)}")
            prompt.content = request.content
        if request.is_default is not None:
            if request.is_default:
                self._clear_default(request.category or prompt.category, exclude_id=prompt_id)
            changes.append(f"is_default: {prompt.is_default}->{request.is_default}")
            prompt.is_default = request.is_default

        prompt.updated_at = datetime.now(timezone.utc).isoformat()
        self._write_markdown(prompt)
        logger.info(f"提示词更新成功: id={prompt_id}, name={prompt.name}, changes=[{', '.join(changes)}]")
        return prompt

    def delete(self, prompt_id: str) -> bool:
        file_path = self.prompts_dir / f"{prompt_id}.md"
        if not file_path.exists():
            logger.warning(f"删除提示词失败，文件不存在: {prompt_id}")
            return False

        prompt = self._parse_markdown(file_path)
        name = prompt.name if prompt else "unknown"
        was_default = prompt.is_default if prompt else False
        self._delete_file(prompt_id)
        logger.info(f"提示词删除成功: id={prompt_id}, name={name}, was_default={was_default}")
        return True

    def set_default(self, prompt_id: str) -> Optional[AnalysisPrompt]:
        prompt = self.get(prompt_id)
        if not prompt:
            return None

        self._clear_default(prompt.category)
        prompt.is_default = True
        prompt.updated_at = datetime.now(timezone.utc).isoformat()
        self._write_markdown(prompt)

        logger.info(f"提示词设为默认: {prompt.name} ({prompt_id})")
        return prompt

    def get_default_content(self, category: str) -> Optional[str]:
        for file_path in self.prompts_dir.glob("*.md"):
            prompt = self._parse_markdown(file_path)
            if prompt and prompt.category == category and prompt.is_default:
                logger.info(f"获取默认提示词: category={category}, id={prompt.id}, name={prompt.name}, length={len(prompt.content)}")
                return prompt.content
        logger.warning(f"未找到默认提示词: category={category}")
        return None

    def _clear_default(self, category: str, exclude_id: Optional[str] = None):
        for file_path in self.prompts_dir.glob("*.md"):
            prompt = self._parse_markdown(file_path)
            if prompt and prompt.category == category and prompt.is_default:
                if exclude_id is None or prompt.id != exclude_id:
                    logger.info(f"清除旧默认提示词: category={category}, id={prompt.id}, name={prompt.name}")
                    prompt.is_default = False
                    prompt.updated_at = datetime.now(timezone.utc).isoformat()
                    self._write_markdown(prompt)
