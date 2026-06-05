# huawei-docs-scraper

从 [developer.huawei.com](https://developer.huawei.com/consumer/cn/doc/) 抓取 HarmonyOS 文档，转换为结构化 Markdown 文件。

## 快速开始

```bash
node scripts/scrape.js
```

按提示选择资料方向：

| 选项 | 用途 | 输出目录 |
|------|------|----------|
| `1` 代码生成所需资料 | API 参考文档 + ArkTS 语言指南 + 权限 + 错误码 | `arkts_code_lookup_references/` |
| `2` 代码审查所需资料 | ArkTS 语言指南 + ArkTS 开发指南 | `arkts_code_review_references/` |
| `3` 代码静态检查规则 | Code Linter 代码检查规则 | `arkts_code_linter_references/` |
| `4` 单元测试所需资料 | 自动化测试框架 + 开发自测试 | `arkts_code_test_references/` |

## 输出结构

**Preset 1**
```
arkts_code_lookup_references/
├── harmonyos_references/       # API 参考文档（含 Kit 子目录）
│   ├── 应用框架/
│   ├── 系统/
│   ├── 媒体/
│   ├── 图形/
│   ├── 应用服务/
│   └── AI/
├── learning-arkts/             # ArkTS语言介绍 + ArkTS编程规范
│   └── *.md
├── app-permissions/            # 应用权限相关文档
│   ├── permissions_list/       # 应用权限列表
│   │   └── *.md
│   └── requesting_permission/  # 申请应用权限
│       └── *.md
└── errcode/                    # ArkTS 错误码
    └── ArkTS（方舟编程语言）/
        └── 错误码/
            └── *.md
```

**Preset 2**
```
arkts_code_review_references/
├── learning-arkts/             # ArkTS语言介绍 + ArkTS编程规范
│   └── *.md
└── 应用框架/                   # ArkTS方舟编程语言 + ArkUI方舟UI框架
    ├── ArkTS（方舟编程语言）/
    └── ArkUI（方舟UI框架）/
```

**Preset 3**
```
arkts_code_linter_references/
└── Code Linter代码检查规则/
    └── 通用规则@typescript-eslint/
        └── *.md
```

**Preset 4**
```
arkts_code_test_references/
├── app-testing/                # 自动化测试框架使用指导
│   └── *.md
└── ide-app-test/               # 开发自测试
    └── *.md
```

## 常用命令

```bash
# 非交互模式
node scripts/scrape.js --preset 1
node scripts/scrape.js --preset 2
node scripts/scrape.js --preset 3
node scripts/scrape.js --preset 4

# 断点续抓
node scripts/scrape.js --preset 1 --resume

# 自定义输出目录
node scripts/scrape.js --preset 2 --output ./my_docs

# 单目录模式（调试用）
node scripts/scrape.js --direct --catalog harmonyos-guides --entry learning-arkts

# 单独运行 Markdown 修复（默认移除 deprecated 内容）
python3 scripts/fix_markdown.py ./arkts_code_lookup_references

# 保留 deprecated 内容
python3 scripts/fix_markdown.py ./arkts_code_lookup_references --no-remove-deprecated
```

## 环境要求

- Node.js 18+
- Python 3.8+（用于 Markdown 自动修复，可选）
- Playwright + Chromium（首次运行自动安装）

详细文档见 [SKILL.md](./SKILL.md)。
