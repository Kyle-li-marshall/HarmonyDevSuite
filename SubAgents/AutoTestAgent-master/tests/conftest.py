"""pytest 全局配置：预置 executor 提示词映射。

部分 executor 模块在本层 import 时即触发 ``load_prompt_by_key``
（如 general/glm/hypium 的 agent 模块级加载系统提示词），需要
config_manager 的 prompts 映射已就绪。此处显式设置映射，避免依赖
被 gitignore 的 config.yaml，也避免各测试文件重复硬编码。
"""

from AutoTest.common.config import config_manager

config_manager._config.prompts = {
    "executor_general": {"name": "general_system", "version": "v1"},
    "executor_glm_zh": {"name": "glm_system_zh", "version": "v1"},
    "executor_glm_en": {"name": "glm_system_en", "version": "v1"},
    "executor_glm_mcp": {"name": "glm_mcp_zh", "version": "v1"},
    "hypium_mcp_system": {"name": "hypium_mcp_system", "version": "v1"},
    "dom_system": {"name": "dom_system", "version": "v1"},
    "verifier_base": {"name": "verify_base_system", "version": "v1"},
    "verifier_one_image": {"name": "one_image_system", "version": "v1"},
    "verifier_dom": {"name": "verifier_dom_system", "version": "v1"},
    "verifier_multi_image": {"name": "multi_image_system", "version": "v1"},
    "verifier_cross_step": {"name": "cross_step_system", "version": "v1"},
    "verifier_refer_image": {"name": "refer_image_system", "version": "v1"},
    "verifier_video": {"name": "video_system", "version": "v1"},
}
