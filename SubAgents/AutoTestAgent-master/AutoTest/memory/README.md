# 记忆系统使用指南

## 简介

本记忆系统参考OpenClaw的设计理念，以Markdown文件为存储介质，实现了持久化记忆功能。系统支持：

- 应用记忆记录（当前页面----指令----决策动作----执行结果）
- 记忆检索（基于应用名称和关键词）
- 自动总结（按应用）
- 统计分析
- 混合搜索（关键词搜索 + 向量搜索框架）

## 目录结构

```
memory/
├── apps/          # 应用记忆文件
├── summary/        # 总结文件
├── test/           # 测试文件
├── memory_manager.py  # 核心管理模块
└── README.md       # 本说明文件
```

## 核心功能

### 1. 记忆管理

- **添加记忆**：记录应用的操作信息，包括当前页面、指令、决策动作和执行结果
- **检索记忆**：基于关键词和应用名称搜索
- **生成总结**：自动生成应用总结
- **统计分析**：提供记忆使用情况统计
- **混合搜索**：结合关键词搜索和向量搜索，提高搜索效率

### 2. 数据存储

- **应用记忆**：按应用名称存储为Markdown文件
- **总结**：按应用名称存储为Markdown文件

## 使用示例

### 基本使用

```python
from memory.memory_manager import memory_manager

# 添加应用记忆
memory_manager.add_memory(
    app_name="测试应用",
    current_page="首页",
    instruction="点击登录按钮",
    decision="执行点击操作",
    execution_result="登录成功",
    metadata={"importance": "high", "tags": ["test", "app"]}
)

# 搜索记忆
results = memory_manager.search_memory("登录")
for result in results:
    print(f"{result['type']}: {result['content'][:100]}...")

# 搜索特定应用的记忆
results = memory_manager.search_memory("登录", app_name="测试应用")

# 生成应用总结
summary = memory_manager.generate_app_summary("测试应用")
print(summary)

# 获取统计信息
stats = memory_manager.get_memory_stats()
print(stats)
```

### 高级使用

```python
# 使用混合搜索（更高效）
results = memory_manager.search_memory_hybrid(
    query="登录",
    app_name="测试应用",
    top_k=3
)

# 获取指定应用的记忆
app_memory = memory_manager.get_app_memory("测试应用")
print(app_memory)

# 获取应用的总结
app_summary = memory_manager.get_app_summary("测试应用")
print(app_summary)
```

## 配置说明

- **存储路径**：默认存储在项目根目录的 `memory` 文件夹中
- **文件格式**：所有记忆都以Markdown格式存储
- **编码**：使用UTF-8编码确保中文支持

## 注意事项

1. 记忆系统依赖于文件系统，确保有足够的磁盘空间
2. 定期备份 `memory` 文件夹以防止数据丢失
3. 避免手动修改生成的Markdown文件，以免影响系统正常运行
4. 对于大量记忆数据，搜索性能可能会受到影响

## 扩展建议

1. 增加记忆优先级管理
2. 添加标签系统，支持更灵活的分类
3. 实现记忆之间的关联关系
4. 开发Web界面，方便查看和管理记忆
5. 集成自然语言处理，提高记忆检索的准确性
6. 实现真正的向量搜索，提升搜索效率和准确性

## 故障排除

- **无法导入模块**：确保 `memory` 文件夹在Python路径中

- **文件权限错误**：确保当前用户有读写 `memory` 文件夹的权限
- **搜索结果为空**：检查关键词是否正确，或是否有对应应用的记忆文件
