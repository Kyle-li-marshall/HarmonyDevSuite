"""
常量定义模块

定义了整个后端应用所需的所有常量，包括目录路径、配置路径、域名映射等。
"""

from pathlib import Path

# ============================================================================
# 根目录定义
# ============================================================================

# dashboard 根目录：所有 dashboard 相关资源的基准路径
DASHBOARD_DIR = Path(__file__).resolve().parent.parent

# 项目根目录：AutoTestAgent 项目根路径
PROJECT_DIR = DASHBOARD_DIR.parent

# ============================================================================
# 目录路径定义
# ============================================================================

# 任务存储目录：用于保存单个任务的元数据和结果
TASKS_DIR = PROJECT_DIR / "reports" / "web_tasks"

# 计划存储目录：用于保存批量执行计划的元数据
PLANS_DIR = PROJECT_DIR / "reports" / "web_plans"

# 对比组存储目录：用于保存对比任务的分组元数据
COMPARISON_GROUPS_DIR = PROJECT_DIR / "reports" / "comparison_groups"

# 资源计划目录：用于保存测试计划资源文件（JSON格式的测试用例集合）
RESOURCES_PLANS_DIR = DASHBOARD_DIR / "resources" / "plans"

# 资源用例目录：用于保存测试用例资源文件
RESOURCES_CASES_DIR = DASHBOARD_DIR / "resources" / "cases"

# 资源提示词目录：用于保存分析提示词文件（markdown 格式）
RESOURCES_PROMPTS_DIR = DASHBOARD_DIR / "resources" / "prompts"

# 标注存储文件：所有用例的人工标注数据，按 uuid 索引，存储在资源用例目录下
ANNOTATIONS_FILE = RESOURCES_CASES_DIR / "case_annotations.json"

# 前端构建目录：用于提供静态文件服务
FRONTEND_DIST_DIR = DASHBOARD_DIR / "frontend" / "dist"

# 本地配置路径：用于保存用户自定义的本地配置
LOCAL_CONFIG_PATH = PROJECT_DIR / "AutoTest" / "config" / "config.local.yaml"

# 配置目录：用于保存服务端口配置
CONFIG_DIR = DASHBOARD_DIR / "config"

# ============================================================================
# 初始化目录（确保所有目录存在）
# ============================================================================

TASKS_DIR.mkdir(parents=True, exist_ok=True)
PLANS_DIR.mkdir(parents=True, exist_ok=True)
COMPARISON_GROUPS_DIR.mkdir(parents=True, exist_ok=True)
RESOURCES_PLANS_DIR.mkdir(parents=True, exist_ok=True)
RESOURCES_CASES_DIR.mkdir(parents=True, exist_ok=True)
RESOURCES_PROMPTS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================================
# 配置文件路径
# ============================================================================

# 端口配置路径：用于保存前端和后端的端口配置
PORTS_CONFIG_PATH = CONFIG_DIR / "ports.yaml"

# ============================================================================
# 用例域名相关常量
# ============================================================================

# 有效域名列表：支持的测试用例域名
VALID_DOMAINS = ["AICoding", "arkweb", "vmall", "知乎", "抖音", "SimpleTest"]

# 域名到文件名的映射：用于生成测试用例文件名
DOMAIN_FILE_MAP = {
    "AICoding": "aicoding",
    "arkweb": "arkweb",
    "vmall": "vmall",
    "知乎": "zhihu",
    "抖音": "douyin",
    "SimpleTest": "simpletest",
}

# ============================================================================
# 文件名处理相关常量
# ============================================================================

# 无效文件名字符：需要替换为下划线的字符
_INVALID_FILENAME_CHARS = '/\\:*?"<>|'