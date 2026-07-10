---
name: assemble-tree-checklist
title: 功能树组装与自检方法论
description: 从functional_registry.json和domain_skeletons构建完整L1-L6 JSON功能树，执行质量自检，调用脚本输出Excel的通用方法论。适用于Android源码逆向生成的功能清单。
---

## 技能核心定位

本 Skill 是一套**功能树组装与质量校验方法论**，教你（LLM）如何从中间产物文件重建功能树、执行自检、输出最终JSON+Excel。

**你（LLM）是核心推理引擎**——你的任务是读取文件、组装树结构、执行语义判断（命名去重、层级合理性验证），然后调用脚本输出。

## 输出路径约束

**硬性规则**：输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| JSON 功能树 | `<cwd>/test_pipeline_outputs/source_analysis/feature_tree.json` |
| Excel 功能清单 | `<cwd>/test_pipeline_outputs/source_analysis/<app_name>_feature_checklist.xlsx` |

规则：
1. 独立调用时，`<output_dir>` = `<cwd>/test_pipeline_outputs/source_analysis/`。
2. 被编排层调用时，使用编排层传入的路径。

## 输入

- **functional_registry.json**：Phase 4产出的所有功能点（含镜像条目）
- **cross_reference_map.json**：跨引用映射关系
- **domain_skeletons目录**：Phase 1-3产出的L2-L4骨架文件
- **输出目录**：当前轮次的输出路径

## 一、功能注册表重建

### 1.1 读取功能注册表

从 `<output_dir>/functional_registry.json` 读取所有功能点条目。这是Phase 4的输出，包含原始域功能点和跨引用镜像条目（由mirror脚本自动生成）。

### 1.2 读取跨引用映射

从 `<output_dir>/cross_reference_map.json` 读取跨引用关系：
```json
{
  "cross_references": [
    {"referenced_domain": "被引用域L1名称", "hub_domain": "枢纽页L1名称", "cross_ref_l2_name": "跨引用L2名称"}
  ]
}
```

### 1.3 读取骨架文件

domain_skeletons目录下每个JSON文件包含一个L1域的L2-L4骨架。逐一读取所有骨架文件，建立完整L1-L4层级结构。

## 二、树组装

> ⚠️ **脚本优先原则**：树组装由 `assemble_tree` 脚本完成（.exe / 无扩展名二进制 / .py，运行时动态判断）。以下 Section 2 内容是脚本内部逻辑说明，仅供理解装配原理参考。Agent 禁止绕过脚本直接执行手动 LLM 组装——手动组装无法保证路径解析和节点插入的机械一致性。

### 2.1 从骨架构建基础树

将所有骨架文件的L1-L4层级合并为一个完整的基础树。

### 2.2 功能点挂载

对functional_registry中的每个条目：
- 解析feature_path（用>分隔）
- 在基础树中找到对应路径
- 将功能点作为该路径下的子节点插入
- depth决定插入深度

### 2.3 跨引用子树组装

对cross_reference_map中的每个映射：
- 在枢纽页L1域下找到跨引用L2节点
- 将被引用域的完整子树（L3-L6）复制到跨引用L2下
- 镜像条目已在functional_registry中，直接挂载

## 三、质量自检

### 3.1 自检清单

逐条检查以下项目：

| 编号 | 自检项 | 失败处理 |
|------|--------|---------|
| 1 | 深度完整性：总叶节点≥动态阈值(基于source_index.json规模推算，最低50)。L5-L6占比作为信息指标输出，不参与 pass/fail 判定 | 不通过 → 标记Warning |
| 2 | 注册表无空条目 | 清理空条目 |
| 3 | 深度分布合理（无L7+） | 截断过深节点 |
| 4 | 容器层级合理 | 调整容器节点 |
| 5 | 语义去重命名（同名合并） | 合并同名节点 |
| 6 | L1数量1-15，且与源码中独立 Activity/Fragment 导航容器数量一致 | 调整L1数量 |
| 7 | 跨引用深度量化：≥被引用域50% | 标记Warning |
| 8 | L1独立性（无枢纽包裹） | 修正结构 |
| 9 | 枚举覆盖完整性：每个 ListPreference 类节点必须有其 entries 展开为子节点；CheckBox/ToggleButton 类节点不拆分子节点（开关状态不是离散选项值） | 缺失→从functional_registry补充或标记Warning |
| 10 | 禁止"列表项"伪容器：树中不得出现名为"列表项"/"条目列表"/"item list"/"条目操作"的中间包裹节点。context_menu 操作应直接挂载到宿主页面下 | 删除伪容器节点，子节点上移至其父节点 |
| 11 | FAB 存在性检查：如果源码中存在 FloatingActionButton（layout XML 或 Java/Kotlin 代码中），功能树中必须有对应的 fab 节点 | 缺失→补充 FAB 节点 |

### 3.2 禁止非导航性中间包装节点

功能树的层级必须反映用户导航路径，禁止：
- "功能详情"/"功能说明"/"详细描述" — 删除并子节点上移
- "所有XX"/"XX列表"/"XX集合" — 直接并列排列
- 唯一允许的中间节点：用户实际需要点击进入的导航层（更多/排序/设置等）

### 3.3 命名规范

- 去冗余：子节点名称不重复父节点语义（父=订单，子=订单详情→子改为"详情"）
- 结构性容器后缀禁止：不添加"页"/"操作"/"管理"/"区块"/"Section"/"卡片"
- 溢出菜单命名一致性：统一使用"更多"

## 四、输出

### 4.1 JSON 功能树结构

```json
{
  "app_name": "AppName",
  "tree": [
    {
      "name": "L1域名",
      "children": [
        {"name": "L2功能", "children": [
          {"name": "L3功能", "children": []}
        ]}
      ]
    }
  ]
}
```

### 4.2 JSON结构验证

输出前验证：app_name非空、tree非空数组、每个节点有name+children、L1数量1-15。验证失败→写Warning标记后继续。

### 4.3 Excel输出（由编排层负责）

⚠️ **本 Skill 不负责调用 write_excel.py**。Excel 生成由编排层（feature-checklist-gen Step 0e）在 assemble-feature-tree agent 返回后调用 write_excel.py 完成。sub-agent 禁止自行生成 Excel。

## 重要原则

1. **从文件重建而非上下文记忆** — 所有数据从functional_registry.json和骨架文件读取
2. **自检是质量保障而非可选步骤** — 每个自检项都必须执行
3. **脚本只做格式化** — write_excel.py不做任何智能决策
