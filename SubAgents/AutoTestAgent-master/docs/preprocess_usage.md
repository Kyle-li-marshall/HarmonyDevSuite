# 任务预处理框架使用指南

> 版本: 1.0  
> 更新日期: 2026-05-12

## 功能概述

任务预处理框架可以将自然语言测试任务拆分为清晰的步骤序列，便于下一层Agent逐步执行。

---

## 配置说明

### 1. 启用预处理

在 `config.yaml` 或 `config.local.yaml` 中配置：

```yaml
agent:
  enable_preprocess: true  # 启用任务预处理（拆分）
```

### 2. 默认配置

```yaml
agent:
  enable_preprocess: false  # 默认不启用预处理
```

---

## 使用方式

### 方式一：直接使用拆分函数

```python
from AutoTest.preprocessor import split_task_async
from AutoTest.common.config import config_manager

# 加载配置
config_manager.load_file_config()
config = config_manager.get_effective_config()

# 拆分任务
result = await split_task_async("打开微信，搜索张三，发送消息'你好'")

# 输出拆分结果
print(result.to_prompt_text())
```

**输出示例**：
```
1. 打开微信应用（预期：微信主界面显示）
2. 点击顶部搜索框（圆形放大镜图标）（预期：搜索输入框获得焦点、键盘弹出）
3. 输入"张三"（预期：搜索框显示"张三"并出现搜索结果）
4. 点击张三联系人项（预期：进入与张三的聊天界面）
5. 点击底部消息输入框（预期：输入框获得焦点）
6. 输入"你好"（预期：输入框显示"你好"）
7. 点击发送按钮（预期：消息成功发送并显示在聊天列表中）
```

---

### 方式二：集成到Agent流程

```python
from AutoTest.common.config import config_manager
from AutoTest.preprocessor import split_task_async

async def execute_task_with_preprocess(task: str):
    """带预处理的任务执行"""
    config = config_manager.get_effective_config()
    
    if config.enable_preprocess:
        # 步骤1：拆分任务
        split_result = await split_task_async(task)
        
        # 步骤2：构建下一层Agent提示词
        agent_prompt = f"""
请按照以下步骤序列执行测试操作：

{split_result.to_prompt_text()}

请逐步骤执行，并验证每个步骤的预期结果是否达成。
"""
        
        # 步骤3：发送给下一层Agent执行
        # ...（调用执行层Agent）
        
        return agent_prompt
    else:
        # 直接执行，不拆分
        # ...（直接调用Agent）
        
        return task
```

---

## 配置参数详解

| 参数名 | 类型 | 默认值 | 说明 |
|-------|------|--------|------|
| `enable_preprocess` | bool | False | 是否启用任务预处理 |

---

## 适用场景

### 推荐启用预处理的场景

1. **复杂任务**：包含多个步骤的长任务
2. **需要验证的任务**：包含明确的预期结果验证点
3. **新手用户**：任务描述不够清晰，需要拆分明确
4. **调试阶段**：需要逐步骤分析执行过程

**示例**：
```
打开微信，搜索张三，发送消息'你好'
→ 拆分为7个步骤，逐步执行
```

---

### 推荐不启用预处理的场景

1. **简单任务**：只有1-2个步骤的简单任务
2. **熟练用户**：任务描述清晰，不需要拆分
3. **性能优先**：减少预处理开销
4. **实时性要求高**：快速执行，不等待拆分

**示例**：
```
打开设置
→ 直接执行，不拆分
```

---

## 性能影响

### 启用预处理

- **优点**：
  - 任务拆分清晰，便于逐步执行
  - 预期结果明确，便于验证
  - 失败时可以定位到具体步骤

- **缺点**：
  - 增加预处理时间（约1-2秒）
  - 增加Token消耗（约200-500 tokens）

---

### 不启用预处理

- **优点**：
  - 减少预处理开销
  - 执行速度更快
  - Token消耗更少

- **缺点**：
  - 复杂任务可能执行不清晰
  - 预期结果不够明确
  - 失败时难以定位问题步骤

---

## 最佳实践

### 1. 根据任务复杂度选择

```python
# 简单任务：不启用预处理
task = "打开微信"
config.enable_preprocess = False

# 复杂任务：启用预处理
task = "打开微信，搜索张三，发送消息'你好'"
config.enable_preprocess = True
```

---

### 2. 动态调整配置

```python
def should_preprocess(task: str) -> bool:
    """根据任务复杂度判断是否需要预处理"""
    # 判断标准：
    # 1. 包含多个步骤（分隔符：->、，）
    # 2. 包含验证关键词（验证、观察、确认）
    # 3. 任务描述长度 > 50字符
    
    has_multiple_steps = '->' in task or task.count('，') > 2
    has_verify_keywords = any(word in task for word in ['验证', '观察', '确认'])
    is_long_task = len(task) > 50
    
    return has_multiple_steps or has_verify_keywords or is_long_task

# 动态调整
if should_preprocess(task):
    config.enable_preprocess = True
```

---

### 3. 结合双层Agent架构

在双层Agent架构中，预处理可以作为Planner的前置步骤：

```python
# 双层架构 + 预处理
async def layered_agent_with_preprocess(task: str):
    if config.enable_preprocess:
        # 预处理：拆分任务
        split_result = await split_task_async(task)
        
        # Planner：生成原子操作指令
        for step in split_result.steps:
            planner_instruction = await planner_agent.generate_instruction(step)
            
            # Executor：执行原子操作
            await executor_agent.execute(planner_instruction)
    else:
        # 传统双层架构
        await planner_agent.plan_and_execute(task)
```

---

## 测试验证

### 测试命令

```bash
# 测试配置加载
python tests/test_config_preprocess.py

# 测试任务拆分（简单任务）
python tests/test_task_splitter.py

# 测试实际用例
python tests/test_real_case.py
python tests/test_case2.py
```

---

### 验证结果

```yaml
# config.yaml
agent:
  enable_preprocess: false

# 运行测试
启用预处理: False
状态: 未启用任务预处理
任务会直接执行，不进行拆分
```

```yaml
# config.local.yaml
agent:
  enable_preprocess: true

# 运行测试
启用预处理: True
状态: 已启用任务预处理
任务会先拆分为步骤序列再执行

拆分结果:
1. 打开微信应用（预期：微信主界面显示）
2. 点击顶部搜索框（预期：搜索输入框获得焦点）
...
```

---

## 常见问题

### Q1: 如何判断是否需要启用预处理？

**答**：根据任务复杂度判断：
- 简单任务（1-2步）：不启用
- 复杂任务（3+步）：启用
- 包含验证的任务：启用

---

### Q2: 预处理会增加多少时间？

**答**：预处理调用模型API，约增加1-2秒，取决于网络和模型响应速度。

---

### Q3: 预处理会增加多少Token消耗？

**答**：约增加200-500 tokens，取决于任务复杂度：
- 简单任务：约200 tokens
- 复杂任务：约300-500 tokens

---

### Q4: 预处理结果可以直接给下一层Agent吗？

**答**：是的，预处理输出的文本格式可以直接作为下一层Agent的提示词：
```python
prompt = result.to_prompt_text()
# 直接插入到下一层Agent提示词中
```

---

### Q5: 预处理是否支持批量任务？

**答**：当前版本支持单个任务拆分，批量任务可以循环调用：
```python
tasks = ["打开微信", "打开设置", "打开相册"]
results = [await split_task_async(task) for task in tasks]
```

---

## 总结

任务预处理框架提供了灵活的配置开关，可以根据实际需求选择启用或禁用。建议：

- **生产环境**：根据任务复杂度动态调整
- **开发调试**：启用预处理，便于逐步分析
- **简单任务**：不启用，减少开销
- **复杂任务**：启用，提高执行清晰度

---

*最后更新: 2026-05-12*
