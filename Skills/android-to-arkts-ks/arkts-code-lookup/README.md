# ArkTS API 知识库查询 Skill

基于 HarmonyOS 官方 API 文档，根据技术方案或应用需求，精准输出所需的 public API 清单及文档路径。

## 目录

- [快速开始](#快速开始)
- [使用说明](#使用说明)
- [运行流程](#运行流程)
- [输出格式](#输出格式)
- [设计思路](#设计思路)
- [参考资料更新](#参考资料更新)
- [文件结构](#文件结构)

---

## 快速开始

### 触发条件

当用户描述技术方案或应用需求、需要了解应使用哪些 API 时，触发此 skill：

| 触发场景 | 示例 |
|---------|------|
| 询问某功能需要哪些 API | "做拍照功能需要哪些 ArkTS 接口？" |
| 技术方案中涉及哪些 HarmonyOS 能力 | "我的方案里有实时语音通话，涉及哪些 Kit？" |
| 查找特定 Kit 的 API | "查一下 Map Kit 有哪些接口可以用" |
| 描述应用需求不确定该用什么 API | "我要做一个 IM 应用需要音视频通话" |

> **不触发**：用户明确要求写/生成 .ets 代码文件时（改用 arkts-code-generation skill）

### 基本用法

```
用户：做一个拍照功能，点击按钮调起相机，拍完显示照片。目标 API 12。需要哪些接口？
Skill：
  1. 确认目标 API 版本（API 12）
  2. 查找相关 API 文档（cameraPicker、Image 组件）
  3. 输出 API 清单，包含文档绝对路径和官方 URL
```

---

## 使用说明

### 1. 目标 API 版本

**每次会话开始时，必须确认目标 API 版本**：

```
"请问您的目标 API version 是多少？（例如：API 12）"
```

这是硬约束：
- 严格禁止列出 `**起始版本：**` 超过目标版本的 API
- 如果所需 API 仅在更高版本可用，需告知用户并提供替代方案

### 2. API 文档查找策略

根据是否知道 API 名称，选择不同策略：

**情况 A - 已知 API 名称（快速路径）**：
```bash
# 直接搜索索引文件
grep "cameraPicker" arkts_code_lookup_indexes/INDEX.md
# 或搜索版本索引
grep "cameraPicker" arkts_code_lookup_indexes/VERSION_INDEX.json
```

**情况 B - 不确定用哪个 API（分层路径）**：
```
1. 读取 arkts_code_lookup_indexes/INDEX_TOC.md → 确定 category（媒体/应用框架/系统...）
2. 读取 arkts_code_lookup_indexes/INDEX_{category}.md → 确定 Kit，找到具体文档路径
3. （应用框架额外步骤）读取 arkts_code_lookup_indexes/INDEX_应用框架_TOC.md → arkts_code_lookup_indexes/INDEX_应用框架_{Kit}.md
```

### 3. 版本预过滤

使用 `VERSION_INDEX.json` 在读取完整文档前先过滤：

```json
{
  "files": {
    "harmonyos_references/媒体/Camera Kit/ArkTS API/cameraPicker.md": {
      "v": 11,
      "permissions": ["ohos.permission.CAMERA"],
      "api_version_overrides": { "PickerProfile": 12 }
    }
  }
}
```

- `"v" > T`（目标版本）→ 跳过整个模块
- `"v" <= T` → 读取文档，但排除 `api_version_overrides` 中版本超过 T 的具体接口

### 4. 输出内容说明

每个 API 条目包含：
- **API / 组件名**：精确的接口/类/组件名称
- **Kit**：所属 Kit 名称
- **起始版本**：版本号 + 是否符合目标版本（✅/❌）
- **Import 语句**：从文档中提取的准确 import
- **核心接口签名**：主要方法/属性签名
- **所需权限**：从 VERSION_INDEX.json 或文档中提取
- **本地文档绝对路径**：skill_root + 相对路径，可直接打开
- **官方文档 URL**：从文档头部 `source:` 字段读取

---

## 运行流程

```
┌─────────────────────────────────────────────────────────────┐
│                      Step 0: 确认 API 版本                    │
│                  "请问您的目标 API version？"                  │
└─────────────────────────────┬───────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Step 1: 分析需求                            │
│         - 识别 HarmonyOS 能力（UI/网络/媒体/AI...）            │
│         - 确定涉及哪些 Kit 和能力模块                          │
└─────────────────────────────┬───────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Step 2: 查找 API 文档                       │
│  ┌─────────────────┐     ┌─────────────────────────────┐    │
│  │ 已知 API 名称    │     │ 不确定用哪个 API             │    │
│  │ → 快速路径       │     │ → 分层路径                   │    │
│  │ grep INDEX.md   │     │ TOC → Category → Kit → File │    │
│  └─────────────────┘     └─────────────────────────────┘    │
│                                                              │
│  版本预过滤：检查 VERSION_INDEX.json，排除超版本 API          │
└─────────────────────────────┬───────────────────────────────┘
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Step 3: 输出 API 清单                       │
│         - API 汇总表（名称/Kit/版本/权限/用途）               │
│         - 每个 API 的详细说明                                 │
│         - 本地文档绝对路径 + 官方文档 URL                      │
│         - 权限汇总表                                          │
└─────────────────────────────────────────────────────────────┘
```

---

## 输出格式

每次查询输出固定结构的 API 清单：

````markdown
## 所需 ArkTS Public API 清单

### 需求分析
[1-3 句话说明涉及哪些 HarmonyOS 能力]

### API 汇总表

| # | API / 组件 | Kit | 起始版本 | 所需权限 | 在本需求中的用途 |
|---|-----------|-----|---------|---------|----------------|
| 1 | `cameraPicker.pick()` | Camera Kit | API 11 ✅ | CAMERA | 调起系统相机 Picker UI |
| 2 | `Image` 组件 | ArkUI Kit | API 7 ✅ | 无 | 显示拍摄的图片 |

> ✅ = 版本符合目标 API；❌ = 超出目标版本，需升级或替换

### 详细 API 说明

#### 1. cameraPicker（Camera Kit）

- **Import**: `import { cameraPicker } from '@kit.CameraKit'`
- **核心接口**: `pick(ctx, mediaTypes, pickerProfile): Promise<PickerResult>`
- **起始版本**: API 11（目标 API 12 ✅）
- **所需权限**: `ohos.permission.CAMERA`
- **本地文档绝对路径**:
  `/absolute/path/to/skill/arkts_code_lookup_references/harmonyos_references/媒体/Camera Kit（相机服务）/ArkTS API/cameraPicker.md`
- **官方文档 URL**: `https://developer.huawei.com/...`
- **用途**: 通过系统 Picker UI 调起相机

### 权限汇总

| 权限名 | 来源 API | 说明 |
|--------|---------|------|
| `ohos.permission.CAMERA` | cameraPicker | user_grant，需声明并运行时申请 |
````

---

## 设计思路

### 核心理念

**"精准定位，不猜测"** — 每个 API 都有据可查，输出的路径和 URL 都从文档中实际提取，不拼接或猜测。

### 设计决策

#### 1. 为什么是 API 清单而不是代码？

| 场景 | 适合工具 |
|------|---------|
| 技术方案评估、确认需要哪些能力 | **本 skill（API 清单）** |
| 已确定方案、需要生成完整代码 | arkts-code-generation skill |

**API 清单的价值**：帮助开发者在编码前了解 API 全貌、版本约束、权限需求，做出更好的技术决策，而不是直接拿到代码后才发现版本不兼容或权限申请流程复杂。

#### 2. 为什么使用分层索引？

| 方案 | 优点 | 缺点 |
|------|------|------|
| 单一大索引 | 查找简单 | 2000+ 行，每次都消耗大量 context |
| **分层索引** | 按需加载，减少 context 消耗 | 需要多步查找 |

**结论**：分层索引更适合 LLM context window 限制，同时保留快速路径用于已知 API 的场景。

#### 3. 为什么需要 VERSION_INDEX？

- **版本约束是硬约束**：用户指定 API 12，就不能用 API 13 的接口
- **提前过滤**：在读完整文档前就知道哪些 API 可用，避免浪费时间
- **权限预知**：`permissions` 字段让代理在读文档时就能获取权限信息

#### 4. 为什么区分 REST API？

部分 Kit 目录下包含 `REST API/` 子目录，描述的是**服务端 → 华为云**的 HTTP 接口。

- **默认不输出**：查找 ArkTS 客户端 API 时，REST API 文档无关
- **明确标注**：仅当用户提到"服务端"、"后端对接"时才引用，并清楚标注

#### 5. 索引文件大小权衡

| 文件 | 大小 | 用途 |
|------|------|------|
| INDEX_TOC.md | 4 KB | 确定分类 |
| INDEX_{category}.md | 10-70 KB | 确定具体文档 |
| INDEX.md | 267 KB | 全量备份 |
| VERSION_INDEX.json | 532 KB | 版本+权限索引 |

**决策**：保持 VERSION_INDEX.json 为单文件，grep 搜索足够快，分层反而增加查找步骤。

---

## 参考资料更新

当 HarmonyOS 发布新版本 API 或文档更新时，按以下步骤操作：

### 1. 抓取最新文档

使用 `huawei-docs-scraper` skill：

```bash
# 进入 scraper 目录
cd skill/huawei-docs-scraper

# 抓取指定分类
python scrape.py --category media --output ../arkts-code-generation/arkts_code_lookup_references/harmonyos_references/

# 或抓取全部
python scrape.py --all
```

### 2. 修复 Markdown 格式

```bash
cd scripts
python fix_markdown.py ../arkts_code_lookup_references/harmonyos_references/

# 如需删除废弃章节
python fix_markdown.py ../arkts_code_lookup_references/harmonyos_references/ --remove-deprecated
```

### 3. 重建索引

```bash
# 生成所有 INDEX*.md
python arkts_code_lookup_indexes/build_index.py

# 生成 VERSION_INDEX.json
python arkts_code_lookup_indexes/build_version_index.py

# 生成权限索引
python arkts_code_lookup_indexes/build_permission_index.py
```

### 4. 验证更新

```bash
# 检查文档数量
find arkts_code_lookup_references/harmonyos_references -name "*.md" | wc -l

# 检查索引一致性
python -c "import json; d=json.load(open('arkts_code_lookup_indexes/VERSION_INDEX.json')); print(len(d['files']))"
```

### 5. 更新 evals（可选）

如果有新的测试场景，更新 `evals/evals.json`：

```json
{
  "id": 4,
  "prompt": "新场景描述...",
  "expected_output": "期望输出...",
  "assertions": [
    { "id": "...", "type": "output_contains", "value": "..." },
    { "id": "no_ets_file_written", "type": "no_file_written" }
  ]
}
```

---

## 文件结构

```
skill/arkts-code-lookup/
├── SKILL.md                    # Skill 定义文件（核心）
├── README.md                   # 本文档
├── Android_HarmonyOS_API_Mapping.md  # Android → HarmonyOS 能力映射速查表
├── evals/
│   └── evals.json              # 测试用例
├── arkts_code_lookup_references/     # 纯文档目录
│   ├── harmonyos_references/   # API 文档（1422 个）
│   │   ├── 应用框架/           # 681 docs
│   │   ├── 系统/               # 201 docs
│   │   ├── 媒体/               # 133 docs
│   │   ├── 应用服务/           # 327 docs
│   │   ├── 图形/               # 53 docs
│   │   └── AI/                 # 27 docs
│   ├── learning-arkts/         # ArkTS 语言资料
│   └── app-permissions/        # 权限资料
│       ├── permissions_list/
│       └── requesting_permission/
└── arkts_code_lookup_indexes/        # 索引文件 + 构建脚本
    ├── INDEX_TOC.md            # 总目录
    ├── INDEX_{category}.md     # 分类索引（6 个）
    ├── INDEX_应用框架_{Kit}.md  # Kit 级索引（14 个）
    ├── INDEX.md                # 全量索引（备份）
    ├── VERSION_INDEX.json      # 版本+权限索引
    ├── PERMISSION_INDEX.md     # 权限类型速查索引
    ├── build_index.py          # 重建 INDEX*.md
    ├── build_version_index.py  # 重建 VERSION_INDEX.json
    └── build_permission_index.py  # 重建 PERMISSION_INDEX.md
```

---

## 相关资源

- [HarmonyOS 开发者文档](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides-V5/application-dev-guide-V5)
- [ArkTS API 参考](https://developer.huawei.com/consumer/cn/doc/harmonyos-references-V5/arkts-apis-overview-V5)
- [huawei-docs-scraper skill](../huawei-docs-scraper/) - 文档抓取工具
