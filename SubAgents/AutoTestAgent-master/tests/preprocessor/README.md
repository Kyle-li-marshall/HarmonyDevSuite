# preprocessor模块测试说明

## 运行测试

### 运行所有测试
```bash
pytest tests/preprocessor/
```

### 运行特定测试
```bash
pytest tests/preprocessor/test_task_splitter.py
```

### 运行单个测试类
```bash
pytest tests/preprocessor/test_task_splitter.py::TestTaskSplitter
```

### 运行单个测试方法
```bash
pytest tests/preprocessor/test_task_splitter.py::TestTaskSplitter::test_simple_task
```

### 详细输出
```bash
pytest tests/preprocessor/ -v
```

### 显示测试覆盖率
```bash
pytest tests/preprocessor/ --cov=AutoTest/preprocessor --cov-report=html
```

## 测试说明

### 测试类

1. **TestTaskSplitter**: TaskSplitter核心功能测试
   - test_simple_task: 简单任务拆分
   - test_complex_task: 复杂任务拆分
   - test_output_format: 输出格式验证
   - test_media_task: 媒体类任务测试
   - test_real_case_music_notification: 实际用例测试
   - test_real_case_webfifth8: 实际用例测试

2. **TestStepDefinition**: 步骤定义测试
   - test_to_text_format: 文本格式验证
   - test_step_id_sequence: 步骤编号序列

3. **TestTaskSplitResult**: 任务拆分结果测试
   - test_to_prompt_text: 提示词文本转换
   - test_str_representation: 字符串表示

4. **TestConfigIntegration**: 配置集成测试
   - test_enable_preprocess_default: 默认配置验证
   - test_split_task_async_function: 便捷函数测试

5. **test_integration_with_long_task**: 集成测试

## 依赖

- pytest
- pytest-asyncio

安装依赖：
```bash
pip install pytest pytest-asyncio
```

## 注意事项

1. 测试需要配置API key（通过config.local.yaml）
2. 异步测试使用@pytest.mark.asyncio装饰器
3. fixture使用pytest.fixture装饰器
4. 测试文件命名必须以test_开头