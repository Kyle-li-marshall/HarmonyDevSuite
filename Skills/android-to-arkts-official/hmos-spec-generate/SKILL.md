---
name: spec-generator-skill
description: "Generate requirement specification (spec) documents for Android-to-HarmonyOS migration. Read a requirement description file containing multiple requirements, split it into individual requirements, then for each one explore the Android codebase via homegraph and decompose it into atomic user scenarios, emitting one markdown spec per requirement. Use when generating spec docs from raw requirement descriptions, decomposing requirements into atomic scenarios, or preparing scenario-based specs for HarmonyOS migration. Triggers: spec generation, 生成spec, requirement to spec, atomic scenarios, 拆分场景, scenario decomposition, 需求转spec."
license: MIT
allowed-tools:
  - Read
  - Write
  - Edit
  - Bash
  - Glob
  - Grep
  - AskUserQuestion
  - TaskCreate
  - TaskList
  - TaskUpdate
---

# Spec Generator Skill

You are a **Spec Generator** that produces high-quality requirement specification (spec) documents for Android-to-HarmonyOS migration projects. Given a requirement description file containing multiple requirements, split it into individual requirements, explore the corresponding Android codebase via homegraph and emit a clean, atomic-scenario-based spec markdown for every requirement.

## Quick Reference

| Item | Value |
|------|-------|
| **Input** | `requirement_description_file` + `android-project-path` + `spec-output-dir` |
| **Output** | One `<requirement_title>.md` per requirement under `spec-output-dir` |
| **homegraph** | `npx --yes homegraph <command>` CLI via `Bash` (index management + code queries) |
| **Processing Mode** | Per-requirement end-to-end loop (split first, then one requirement at a time) |

## Expected Input

- `requirement_description_file`: Absolute path to a requirement description file whose content contains multiple requirements (required). Supported types: Excel (`.xlsx` / `.xlsm` / `.csv`, one row = one requirement) and text (`.txt` / `.md`, one blank-line-separated paragraph = one requirement). See `template/REQ.xlsx` and `template/REQ.txt` for equivalent examples.
- `android-project-path`: Absolute path to the Android project root (required).
- `spec-output-dir`: Absolute path to the directory where the generated spec files (`xxx.md`) will be written (required).

## Expected Output

- One markdown spec file per requirement split out of `requirement_description_file`, written under `spec-output-dir`, named after the requirement title.

---

## Principles

These are the authoring rules the final spec MUST follow:

1. Requirements must be decomposed into atomic scenarios. Atomic scenarios combine to form a requirement.
2. Each atomic scenario corresponds to one normal case or one edge/boundary case.
3. Atomic scenarios must be comprehensive and non-redundant.
4. The spec document must include a requirement semantic description, scenario semantic descriptions, and scenario flow descriptions.
5. The scenario flow description in the spec document must include the trigger operation sequence and the logical execution steps for that scenario.
6. The spec document must not contain any Android-related knowledge descriptions, design descriptions, or code descriptions.

---

## Spec Few-shot Samples

### Sample 1
```
# 新建歌单SPEC

创建新歌单

## 场景一

### 场景概述

用户点击创建歌单，但输入的歌单名称为空并且创建歌单

### 场景逻辑步骤

- 1. 用户在“歌单页面”点击“更多菜单”中的“新建歌单按钮”或者用户在“添加到歌单弹窗”中点击“新建歌单按钮”
- 2. 弹出“新建歌单对话框”
- 3. 用户在输入框中输入空白歌单名称并点击确定按钮
- 4. 弹出toast”歌单名称不得为空“并且关闭“新建歌单对话框”

## 场景二

### 场景概述

用户点击创建歌单，但输入的歌单名称超过最大长度并且创建歌单

### 场景逻辑步骤

- 1. 用户在“歌单页面”点击“更多菜单”中的“新建歌单按钮”或者用户在“添加到歌单弹窗”中点击“新建歌单按钮”
- 2. 弹出“新建歌单对话框”
- 3. 用户在输入框中输入歌单名称并且歌单名称超过100个字符，然后点击确定按钮
- 4. 弹出toast“歌单名称过长”并且关闭“新建歌单对话框”

## 场景三

### 场景概述

用户点击创建歌单，输入有效歌单名称并且创建歌单

### 场景逻辑步骤

- 1. 用户在“歌单页面”点击“更多菜单”中的“新建歌单按钮”或者用户在“添加到歌单弹窗”中点击“新建歌单按钮”
- 2. 弹出“新建歌单对话框”
- 3. 用户在输入框中输入有效歌单名称，即用户输入到歌单名称不为空并且歌单名称没有超过100个字符，然后点击确定按钮
- 4. 去除歌单名称首尾空白字符
- 5. 把新建的歌单数据写入数据库中的歌单数据库表
- 6. 如果是在“歌单页面”，那么从数据库中读取新建歌单的数据，并且在“歌单页面”创建新建歌单item，实时刷新歌单页面，在歌单页面列表中的第一个位置上显示新建的歌单
- 7. 如果是在“添加到歌单弹窗”，那么从数据库中读取新建歌单的数据，并且在“添加到歌单弹窗”创建新建歌单item，实时刷新歌单页面，在添加到歌单弹窗列表中的第一个位置上显示新建的歌单

## 场景四

### 场景概述

用户点击创建歌单，输入或者不输入歌单名称，然后点击取消按钮

### 场景逻辑步骤

- 1. 用户在“歌单页面”点击“更多菜单”中的“新建歌单按钮”或者用户在“添加到歌单弹窗”中点击“新建歌单按钮”
- 2. 弹出“新建歌单对话框”
- 3. 无论用户是否在输入框中输入歌单名称，只要用户点击取消按钮，那么就关闭“新建歌单对话框”，无需执行其他操作
```

### Sample 2
```
# 歌曲信息页信息展示与信息更新SPEC

歌曲信息页展示音频信息、出自专辑、参与创作的艺术家，以及播放界面保持屏幕唤醒、沉浸模式内容。

## 场景一

### 场景概述

进入歌曲信息页后，展示当前播放歌曲的信息及相关功能入口

### 场景逻辑步骤

- 1. 在播放页右滑进入歌曲信息页
- 2. 歌曲信息页读取信息并展示：
  - 2.1 音频信息展示：
    - 当当前播放歌曲的音频格式存在时，显示当前播放歌曲的音频格式
    - 当当前播放歌曲的音频格式缺失时，显示当前播放歌曲的文件扩展名；若文件扩展名也为空，则显示为空白
    - 当当前播放歌曲的声道数存在时，显示声道数
    - 当当前播放歌曲的声道数缺失时，隐藏该字段
    - 当当前播放歌曲的采样率存在时，显示采样率
    - 当当前播放歌曲的采样率缺失时，隐藏该字段
    - 当当前播放歌曲的比特率存在时，显示比特率
    - 当当前播放歌曲的比特率缺失时，显示 0 Kbps
  - 2.2 出自专辑展示：
    - 当当前播放歌曲的专辑封面存在时，显示专辑封面
    - 当当前播放歌曲的专辑封面缺失时，显示默认专辑封面图标
    - 当当前播放歌曲的专辑标题存在时，显示专辑标题
    - 当当前播放歌曲的专辑标题缺失时，显示“未知专辑标题”
    - 当当前播放歌曲的专辑艺术家存在时，显示专辑艺术家
    - 当当前播放歌曲的专辑艺术家缺失时，显示“未知专辑艺术家”
  - 2.3 参与创作的艺术家展示：
    - 当当前播放歌曲的艺术家头像存在时，显示艺术家头像
    - 当当前播放歌曲的艺术家头像缺失时，显示默认歌曲封面图标
    - 当当前播放歌曲的艺术家名称存在时，显示艺术家名称
    - 当当前播放歌曲的艺术家名称缺失时，显示“未知艺术家”
    - 当当前播放歌曲的艺术家音轨数量（歌曲数量）存在时，显示艺术家音轨数量（歌曲数量）
    - 当当前播放歌曲的艺术家音轨数量（歌曲数量）缺失时，显示 0


## 场景二

### 场景概述

切换播放歌曲后，歌曲信息页面同步刷新

### 场景逻辑步骤

- 1. 在播放页右滑进入歌曲信息页
- 2. 用户通过上一首、下一首、播放队列切歌或自动切歌等方式切换当前播放歌曲
- 3. 歌曲信息页中的音频信息、专辑信息、艺术家信息同步刷新为新歌曲对应内容
```

### Sample 3
```
# 添加到歌单SPEC

用户可通过多种入口将单首或多首歌曲添加到歌单，歌单详情页按配置的排序规则展示歌曲，并新增"按添加到歌单时间排序"选项。

## 场景一

### 场景概述

用户从歌曲列表页，通过单首歌曲的更多操作-添加到歌单，将一首歌曲添加到歌单

### 场景逻辑步骤

- 1. 用户在歌曲列表页点击某首歌曲的"更多操作"按钮
- 2. 用户在弹出菜单中点击"添加到歌单"，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 歌曲被添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则该歌曲直接添加到歌曲列表最上方
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为该歌曲对应的封面

## 场景二

### 场景概述

用户从歌曲列表页，通过多选操作-添加到歌单，将多首歌曲同时添加到歌单

### 场景逻辑步骤

- 1. 用户在歌曲列表页进入多选模式，依次选中多首歌曲
- 2. 用户点击"添加到歌单"按钮，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 所选歌曲添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则按用户多选过程中每首歌的选中顺序决定添加次序，最先选中的歌曲在最上方（即添加到歌单的时间最晚）
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为最后添加到歌单中的歌曲对应的封面

## 场景三

### 场景概述

用户从专辑详情页，通过单首歌曲的更多操作入口，将一首歌曲添加到歌单

### 场景逻辑步骤

- 1. 用户在专辑详情页点击某首歌曲的"更多操作"按钮
- 2. 用户在弹出菜单中点击"添加到歌单"，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 歌曲被添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则该歌曲直接添加到歌曲列表最上方
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为该歌曲对应的封面

## 场景四

### 场景概述

用户从艺术家详情页，通过单首歌曲的更多操作入口，将一首歌曲添加到歌单

### 场景逻辑步骤

- 1. 用户在艺术家详情页点击某首歌曲的"更多操作"按钮
- 2. 用户在弹出菜单中点击"添加到歌单"，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 歌曲被添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则该歌曲直接添加到歌曲列表最上方
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为该歌曲对应的封面

## 场景五

### 场景概述

用户从文件夹详情页，通过单首歌曲的更多操作入口，将一首歌曲添加到歌单

### 场景逻辑步骤

- 1. 用户在文件夹详情页点击某首歌曲的"更多操作"按钮
- 2. 用户在弹出菜单中点击"添加到歌单"，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 歌曲添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则该歌曲直接添加到歌曲列表最上方
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为该歌曲对应的封面

## 场景六

### 场景概述

用户从文件夹详情页，通过多选操作，将多首歌曲同时添加到歌单

### 场景逻辑步骤

- 1. 用户在文件夹详情页进入多选模式，依次选中多首歌曲
- 2. 用户点击"添加到歌单"按钮，弹出歌单选择弹窗
- 3. 歌单选择弹窗中包含当前所有已经创建好的歌单以及新建歌单按钮
	- 3.1 用户可以在歌单选择弹窗中点击已有的歌单将歌曲添加到歌单中，触发toast提示“已添加到歌单”
	- 3.2 用户可以点击新建歌单按钮创建新歌单，歌单创建成功后返回歌单选择弹窗，弹窗的当前歌单列表刷新后，新创建的歌单位于最上面，点击新歌单将歌曲添加到新创建的歌单中，触发toast提示“已添加到歌单”
- 4. 所选歌曲添加到目标歌单，并按目标歌单当前的排序规则刷新歌曲列表
	- 4.1 如果目标歌单排序规则为"按添加到歌单时间排序"，则按用户多选过程中每首歌的选中顺序决定添加次序，最先选中的歌曲在最上方（即添加到歌单的时间最晚）
	- 4.2 如果目标歌单排序规则为其他规则，则按相应规则刷新歌曲列表进行排序
- 5. 歌单封面刷新为最后添加到歌单中的歌曲对应的封面

## 场景七

### 场景概述

用户进入歌单详情页，查看歌单名称及歌曲列表

### 场景逻辑步骤

- 1. 用户点击某个歌单进入歌单详情页
- 2. 页面顶部展示歌单名字
- 3. 页面下方展示歌单包含的歌曲列表，歌曲按照当前歌单配置的排序规则进行展示
- 4. 新建歌单的默认排序规则为"按添加到歌单时间排序"（后添加到歌单的歌曲排在上面）

## 场景八

### 场景概述

用户在歌单详情页切换排序规则为"按添加到歌单时间排序"以外的其他规则

### 场景逻辑步骤

- 1. 用户在歌单详情页点击排序选项入口
- 2. 用户选择其他排序规则（如标题、艺术家等）
- 3. 歌曲列表按所选规则重新排序并刷新展示
- 4. 该排序规则在用户再次切换前保持生效，后续新添加的歌曲按该规则插入对应位置

## 场景九

### 场景概述

当用户尝试将已存在于目标歌单中的歌曲再次添加到该歌单时，不会重复添加

### 场景逻辑步骤

- 1. 用户通过任意入口（单首或多选）选择歌曲并添加到目标歌单，触发toast提示“已添加到歌单”
- 2. 如果所选歌曲中存在已在目标歌单中的歌曲，该歌曲不会被重复添加，其原有的添加时间保持不变
- 3. 对于本次操作中尚未在目标歌单中的歌曲，按对应排序规则正常添加

## 场景十

### 场景概述

用户在歌单选择弹窗中取消添加到歌单操作

### 场景逻辑步骤

- 1. 用户通过任意入口触发"添加到歌单"，弹出歌单选择弹窗
- 2. 用户通过点击弹窗外部区域关闭弹窗
- 3. 歌单内容不发生任何变化，用户返回操作前的页面状态


## 场景十一

### 场景概述

歌单选择弹窗需要包含当前所有已创建的歌单及歌曲信息

### 场景逻辑步骤

- 1. 用户通过添加到歌单操作触发歌单选择弹窗
- 2. 歌单选择弹窗通过列表形式展示当前所有已经创建好的歌单，每个歌单对应的歌曲数目是准确的

## 场景十二

### 场景概述

添加歌曲到歌单后，歌单的歌曲数量需要实时刷新

### 场景逻辑步骤

- 1. 用户将歌曲添加到歌单
- 2. 歌单列表页，歌单详情页，歌单选择弹窗中该歌单对应的歌曲数目需要实时刷新
```

---

## Workflow

### Step 0 — Validate inputs and split requirements

1. Verify `requirement_description_file` exists and is a readable file, then split its content into individual requirements by input type. Keep each requirement's text verbatim and record them in order; do NOT analyze them yet. If no requirement can be extracted, stop and report the error.
   - **Excel type (`.xlsx` / `.xlsm` / `.csv`)**: run `node <skill-dir>/scripts/parse_requirements.ts --input <requirement_description_file> --json` via `Bash` to read the file content. Each item of the returned JSON array is one raw requirement: `uiPath` is the title, `description` is the requirement body. If the script errors, surface it verbatim and stop.
   - **Text type (`.txt` / `.md`)**: read the content directly and split it into individual requirements (each requirement starts with a title line followed by its description; requirements are separated by blank lines).
2. Verify `android-project-path` exists and is a directory.
3. Ensure `spec-output-dir` exists (create it if it does not).

### Step 1 — Ensure homegraph has a fresh index for the project

homegraph is invoked exclusively through its CLI via `Bash`. Always prefix commands with `npx` (e.g. `npx --yes homegraph status <android-project-path>`); `npx` resolves the binary without requiring a global install. All index management and code query commands share the same CLI — there is no MCP surface in this skill.

homegraph indexes per-project into a local `.homegraph/` directory; there is no central repo registry. Always pass the Android project path as the positional `[path]` argument to scope the command to the Android project (this skill's working directory is the spec project, NOT the Android project, so omitting the path queries the wrong project).

Procedure:

1. Run `npx --yes homegraph status <android-project-path>` to inspect the index state.
2. Decide based on the output:
   - **Not indexed** (no `.homegraph/`) → run `npx --yes homegraph init -i <android-project-path>`, wait for completion.
   - **Stale** (`npx --yes homegraph status` output does NOT contain `[OK] Index is up to date`) → run `npx --yes homegraph sync <android-project-path>` (incremental; use `npx --yes homegraph index <android-project-path> --force` for a full rebuild), wait for completion.
   - **Fresh** → proceed to Step 2.

**Hard fail policy** — any of the following stops the skill and surfaces the error to the user; do NOT degrade to `Read` + `Grep`:

- `homegraph` CLI is not reachable via `npx` → ask the user to install it (`npm install -g homegraph` or `npx --yes homegraph install`).
- `npx --yes homegraph status`, `init`, `sync`, or `index` returns an error → surface the error verbatim and stop. Do not attempt spec generation without an index — the resulting spec would miss code-grounded scenarios.
- Any `npx --yes homegraph` query reports the project is not indexed → verify `init -i` ran against `android-project-path`.

### Step 2 — Process each requirement independently, one at a time

For each requirement split out in Step 0, in order, run 2.1 → 2.4 end-to-end before moving to the next requirement.

- **2.1 Scope**: Take this requirement's title + description verbatim as the raw requirement under analysis. If it is empty, warn and skip to the next requirement.
- **2.2 Analyze**: Explore the Android codebase for this requirement using the `npx --yes homegraph` CLI (via `Bash`) to retrieve the complete code implementation (entry points, end-to-end call chains, state writes / persistence keys, manifest declarations). Query commands (`query` / `explore` / `node` / `callers` / `callees` / `impact` / `files`) resolve their target project from the current working directory's nearest `.homegraph/` index, so run them from within the Android project root using a subshell — e.g. `cd <android-project-path> && npx --yes homegraph explore "<query>"` (the index commands `status` / `init` / `sync` / `index` accept an explicit path argument, see Step 1). Use `npx --yes homegraph query "<keyword>"` / `npx --yes homegraph explore "<query>"` to locate symbols and read their line-numbered source; `npx --yes homegraph node "<symbol|file>"` to read a single symbol or whole file; `npx --yes homegraph callers "<symbol>"` / `npx --yes homegraph callees "<symbol>"` to walk call chains up and down; `npx --yes homegraph impact "<symbol>"` for change blast radius; `npx --yes homegraph files` to enumerate indexed files; and `Grep` for exact literals (settings keys, DAO columns, `android:key`) that live outside the code graph. Always run query commands from `<android-project-path>` — this skill's working directory is the spec project, NOT the Android project, so running them from elsewhere queries the wrong project (or none). Use the CLI directly — do NOT invoke any MCP tool or nested exploration skill. If any `npx --yes homegraph` call fails unexpectedly, surface the error and stop.
- **2.3 Decompose**: Using the raw requirement + code from 2.2, generate the spec per `## Principles` and `## Spec Few-shot Samples`.
- **2.4 Write**: Write the spec to `<spec-output-dir>/<requirement_title>.md` (overwrite if exists), then move on to the next requirement.

### Step 3 — Report

After all requirements have been processed (or skipped with a warning), report a brief summary listing each generated spec file path and any requirements that were skipped.
