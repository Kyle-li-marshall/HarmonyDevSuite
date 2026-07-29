# iOS UI 抓取能力设计与执行方案（对齐 Android `android_parse_fast.py`）

**状态**: 已评审（独立 agent 评估结论：有条件可行，无硬伤）
**目标**: 为 `hmos-ui-capture-crawl` 增加 iOS 端页面抓取能力，产出与 Android **逐字节对齐**的页面快照契约，供下游 `hmos-batch-ui-align` 零改动消费。
**驱动**: WebDriverAgent (WDA, Appium 标准) HTTP JSON API
**结构**: 新增独立脚本 `scripts/ios_parse_fast.py`，复用 Android 脚本的 `PageCrawler` 遍历/断点续跑/报告逻辑，仅重写「设备层」+「视图树解析层」。

---

## 1. 背景与现状

### 1.1 Android 侧现有实现

真实来源：`skills/hmos-ui-capture-crawl/scripts/android_parse_fast.py`（约 1600 行），被 `hmos-batch-ui-align` 步骤 3 强制 Bash 触发。两层结构：

- **`ADBHelper`（设备层，强绑定 ADB）**：`check_device` 自动选在线设备 / `tap` / `long_press` / `press_back` / `scroll_to_position` / `dump_xml_quick`+`get_view_xml_fast`（`uiautomator dump`）/ `screencap_bytes`+`take_screenshot` / `get_current_activity`（`dumpsys activity/window`）/ `wait_for_idle`（`dumpsys window animator` 判动画 + `mCurrentFocus` 判焦点稳定）/ `grant_runtime_permissions`（`pm grant`）/ `force-stop`+`am start` 重启。
- **`PageCrawler`（遍历层，基本平台无关）**：BFS 队列；点击前 `dump_xml_quick` 轻量探测；`page_signature`（`activity_key` + 可点击元素特征 md5）去重；重启回放式导航 `restart_to_root`/`navigate_via_restart`（force-stop → relaunch → 回放 click_path，每步用签名校验 activity 匹配）；`find_scrollable_containers`+`scroll_and_dump` 长页面滚动补采；失败路径剪枝；`queue_checkpoint.json` 断点续跑；`generate_html_report`。

### 1.2 产物契约（iOS 必须逐字节复刻）

```
ui_info_root/
├── page_NNNN_<ScreenName>/
│   ├── screenshot.png                       # 主截图；长页面另有 screenshot_scroll_N.png
│   ├── view.xml                             # 视图树（Android=uiautomator dump；iOS=WDA /source XML）
│   └── meta.json                            # page_id/label/timestamp/activity_info/clickable_count/
│                                            #   clickable_elements/scroll_container_bounds/screenshot(s)/
│                                            #   view_xml(s)/click_path/came_from/trigger_element
├── index.json                               # 全量页面索引（也用于断点续跑）
└── report.html                              # 可视化总览
```

meta.json 字段名、目录命名规则（`page_%04d_<name>`）、`clickable_elements` 里每个元素的键（`class/text/resource-id/content-desc/bounds/center/long-clickable/scroll_index`）**必须与 Android 完全一致**，否则下游解析失效。

### 1.3 差距

`hmos-ui-capture-crawl` 在 `ios` 分支上**完全未适配 iOS**（不在 `main...ios` diff 中）。已适配的只是源码分析侧（spec/logic）。本方案补齐设备端抓取。

---

## 2. 已定型的设计决策

1. **驱动 = WebDriverAgent (WDA)**。`/source?format=xml`、`/screenshot`、`/wda/tap`、`/wda/touchAndHold`、`/wda/dragfromtoforduration`、`/wda/apps/launch|terminate`、`/wda/activeAppInfo` 全走 HTTP。选它因为 `/source` 出 XML 最贴近 uiautomator，解析/签名逻辑改动最小，且模拟器+真机同一套 API。
2. **设备形态无关（对齐 Android）**。核心原语一律走 WDA（模拟器/真机通吃，`--udid` 对标 Android `--device`）；`xcrun simctl` 只作「默认自动启一台已启动模拟器」的便利兜底，**不进核心能力热路径**。
3. **代码结构 = 并行独立脚本** `scripts/ios_parse_fast.py`，复用 `PageCrawler`，只重写 `IOSDriver`（替 `ADBHelper`）+ iOS 视图树解析函数。对现有 Android 路径**零回归风险**。
4. **入参对标**：`--bundle-id`（对标 `--package`）+ `--output` + `--udid`（对标 `--device`）+ `--wda-url`（默认 `http://127.0.0.1:8100`）。
5. **产物契约与 Android 逐字节对齐**，下游零改动。

---

## 3. 能力映射表（Android → iOS 一一对应）

| Android（ADB / uiautomator） | iOS（WDA） |
|---|---|
| `adb devices` / `check_device` 自动选设备 | `GET /status` 校验 WDA 就绪 + `xcrun simctl list devices booted`（兜底自动启模拟器） |
| `uiautomator dump` → view.xml | `GET /source?format=xml`（XCUIElement 树） |
| `screencap -p` | `GET /screenshot`（base64 PNG）或 `xcrun simctl io booted screenshot` |
| `input tap` | `POST /session/:id/wda/tap` |
| `input swipe`（长按/滚动） | `POST /session/:id/wda/touchAndHold`（长按）、`/wda/dragfromtoforduration`（滚动） |
| `keyevent BACK` | best-effort：点视图树里导航栏返回按钮，兜底左缘 edge-swipe（**非核心遍历依赖**） |
| `am force-stop` / `am start --activity-clear-task` | `/wda/apps/terminate` + `/wda/apps/launch`（无强制清栈，见缺陷 C） |
| `dumpsys` 取 Activity/focus | `GET /wda/activeAppInfo`（bundleId、pid）+ 导航标题 |
| `pm grant` / `appops` | `xcrun simctl privacy grant`（仅模拟器）；真机运行时自动接受弹窗（见缺陷 E） |
| bounds `[x1,y1][x2,y2]` | WDA 节点 `x/y/width/height` → center |
| clickable/resource-id/content-desc | 启发式（见 §4.1）/ `name`(accessibilityIdentifier) / `label`|`value` |
| `find_scrollable_containers` | type ∈ {ScrollView, Table, CollectionView} |
| `page_signature`（activity_key + 特征哈希） | `screen_key` 布局模板哈希（见 §4.2，无第二级哈希） |

---

## 4. 关键设计（评估结论转化为具体方案）

> 评估发现 iOS 特有落差集中在 Android 「框架白送」的两个原语：可点击标志位、Activity 稳定身份。以下 §4.1–§4.5 是必须落地的前置条件。

### 4.1 可点击元素启发式（缺陷 A — 高）

XCUI 无 `clickable` 位，需启发式对齐 Android 的 `get_clickable_elements`，输出结构保持一致（含 `long-clickable` 键）：

- **纳入条件**：`enabled == true` **且** `visible == true`（或 rect 在窗口内）**且** 满足以下任一：
  - `type` ∈ 交互白名单：`Button`、`Cell`、`Link`、`SegmentedControl`、`Switch`、`TextField`、`SecureTextField`、`SearchField`、`Slider`、`Stepper`、`PageIndicator`、`TabBar` 子项、`MenuItem`、`Key`；
  - 或元素带非空 `name`(accessibilityIdentifier) 且 `type ∈ {StaticText, Image, Other}` 且被标注 `accessible == true`（弱信号，实测调参）。
- **checkable → `Switch`**（`value` 0/1）。
- **ListView/GridView 子项 → `Cell`**（比 Android 更干净）。
- **long-clickable**：iOS 基本无对应，默认 `false`；可选对特定类型尝试 `touchAndHold`。
- **防狂点**：默认**不**把裸 `StaticText`/裸 `Other` 排入队列；用类型白名单 + `hittable` 收敛。**需实测过点/漏点率并调白名单**。
- **性能**：`/source` 在复杂 App 上慢且可能返回超大树 → 限制 snapshot 深度、加超时与重试。

### 4.2 屏幕身份与图模型（缺陷 B — 高，最关键；2026-07-08 重设计）

iOS 无 Activity，bundleId 全 App 恒等。Android 的 `activity_key` 是 OS 带外给出的**命名**身份；iOS 的身份必须从视图树**计算**，因此所有比较必须按「允许内容漂移、只认结构」设计。借鉴 [app-explorer](https://github.com/RevylAI/app-explorer) 的判据：**布局模板相同 = 同一屏幕**（同布局不同数据 —— 列表行数、文案、数值 —— 是同一屏）。

**屏幕身份 `screen_key` = 布局模板哈希**（`_template_tree`）：

- 只保留元素**类型层级结构**，丢弃全部文案 / value / rect；
- **同型兄弟子树折叠**为一个（N 行列表 ≡ 1 行 → 行数变化不改变身份）；
- 稳定标识仅取 `name != label` 的 `name`（显式 accessibilityIdentifier；`name == label` 时它就是显示文本，动态），且仅限**滚动容器外**（滚动区 = 数据区，标识可能随数据生成）；
- `Keyboard` 子树不参与模板（焦点变化不构成新屏）；overlay（`Alert`/`Sheet`/`Popover`/`ActionSheet`）天然含在模板中，键后缀仅为日志可读。
- 不再有第二级特征哈希（`page_signature` 已删除）—— 那是身份不稳时的补丁，锚稳了即冗余。

**图模型 frontier（替代「路径 × 元素实例」队列）**：

- 节点表 `screens[screen_key] = {page_id, path(规范点击路径), step_keys(逐步期望模板键), fail_count}`；
- 边 = `(来源 screen_key, 元素语义 id)`；语义 id = `(class, resource-id, text, content-desc, ordinal)`，**不含 bounds**（坐标漂移不再造成重复入队），同屏同语义重复元素靠 `ordinal`（快照内序号）消歧；
- **边级去重发生在出队时、导航之前** —— 重复边一次设备操作都不花（旧版在 tap 之后判重，每条重复边仍付全价 restart+重放）；
- **共享 chrome 全局一次**：滚动容器外、语义 + bounds 均相同的元素（tab bar 等固定框架）跨屏幕只探索一次；
- **同构代表采样**：滚动区内子树模板相同的元素 ≥ `SAMPLE_GROUP_MIN` 个视为数据列表，每组只探索前 `SAMPLE_KEEP` 个（同模板行通向同一详情模板），丢弃量打印不静默。

**探测时序**：tap 后 `_settled_screen()` 等连续两次 dump 模板键一致（上限 `SETTLE_TIMEOUT_S`）再判重；`capture_page` 之后以落盘 `view.xml` 重算身份并**必须再查一次重**（否则探测态 ≠ 定型态时同屏反复落库）。

**替换两处对 `activity_key` 的依赖**：去重 = `screens` 节点表命中；导航自校验 = `navigate_via_restart` 逐步比较 `step_keys[i]`（模板级，内容变化不算跑偏）。检查点语义：队列耗尽才删 `queue_checkpoint.json`；因 `max_pages` 停止则保留剩余边，调大上限即精确续跑。

### 4.3 坐标空间：points vs pixels（缺陷 D — 中偏高，易静默错位）

- WDA `/source` 的 rect 与 `/wda/tap` 都是**逻辑 points**；`/screenshot` PNG 是**像素**（Retina 2x/3x）。
- **策略**：点击/滑动**用 points**（WDA 原生）；但写入 meta.json 的 `bounds`/`center` 一律换算成 **pixels = points × scale**，使其与 `screenshot.png` 像素严格对齐、复刻 Android 契约（Android 三者同像素空间 1:1）。
- `scale` 由 `screenshot 尺寸 / window(source 根节点) 尺寸` 推出。
- 过滤 scroll 容器里 rect 超出窗口/为负的**离屏元素**（Android dump 基本只报可见 bounds，iOS `/source` 会报全 content）。
- **建议 golden test**：截图上叠加换算后的 bounds 目视校验。

### 4.4 重启回放的确定性根（缺陷 C — 中）

- iOS 无 `--activity-clear-task` 等价强制清栈；`/wda/apps/terminate` + `/wda/apps/launch` 冷启后显示啥取决于 App 状态恢复（UIStateRestoration/scene restoration）。
- **不是硬伤**：WDA 是独立 xctest runner 进程，terminate/launch 目标 App **不杀 WDA、session 不需重连**（`/wda/apps/*` 正为此设计）。「App 恢复上次界面」Android 本身也遇到（已有 recovery-clicks + back 兜底），属两端共有。
- **纯 iOS 增量**只是「少了强制清栈保证」。方案：terminate+launch 回根后，用 §4.2 的结构化 `screen_key` 校验是否到根，配合已有 recovery-clicks；模拟器可用 `simctl` 卸载重装做硬复位，真机硬复位较难。**需实测目标 App 冷启是否稳定回根**。

### 4.5 授权与设备形态（缺陷 E — 中）

- `simctl privacy grant` **仅模拟器**；iOS 真机**无命令行预授权**手段。
- **模拟器**：`xcrun simctl privacy <udid> grant all <bundleId>`，完全对齐 Android。
- **真机**：改为**运行时自动接受系统弹窗**（WDA `acceptAlertButtonSelector` / Appium `autoAcceptAlerts`，点击循环里检测并处理 `Alert`）。ATT 等仍可能挡路。
- **诚实声明**：模拟器完全对齐；真机保留「无法预授权」缺口，需在 SKILL.md 与本文档写明——「设备形态无关」对模拟器成立、对真机部分成立。

### 4.6 wait_for_idle（缺陷 F — 中）

- WDA 默认每条命令 `waitForQuiescence(含动画)`，在常驻动画页（loading 菊花）可能长阻塞/超时，比 Android 更糟。
- **方案**：IOSDriver 默认 `shouldWaitForQuiescence = false`，改 Android 式「轮询 `/source` 稳定（连续两次视图树 key 集合相同）+ 硬超时兜底（超时即继续）」。

### 4.7 press_back（低 — 基本不算缺陷）

- 爬虫核心靠「重启回放」到达每个节点，`press_back` 仅是 `restart_to_root` 的兜底。保持 best-effort：优先点导航栏返回按钮，兜底 edge-swipe；**恢复策略以 terminate+relaunch 为准**，不让遍历正确性依赖 iOS 返回手势。

### 4.8 明确不做（两端共有的局限，本次不设计）

登录门禁 / 数据条件 / 手势专属页爬不到；BFS 覆盖不全；冷启「App 自恢复上次界面」（Android 也有）。

---

## 5. 实施阶段

> 评估强烈建议：**先做最高风险 spike，不要直接写全量爬虫**。缺陷 B（屏幕身份稳定性/去重命中率）、缺陷 C（terminate+relaunch 回根确定性）若不过关，整套 BFS 不成立。

### Phase 0 — 环境探针 & 依赖
- 确认 `xcrun simctl` 可用、能启一台 booted Simulator。
- 部署/启动 WebDriverAgent（建议用 Appium 预置 WDA），确认 `GET /status` 返回就绪。
- 端口转发（真机需 iproxy/usbmux）。文档化 setup 步骤写入 SKILL.md。

### Phase 0.5 — 高风险 Spike（**先做，门槛**）
在 1–2 个真实 iOS App 上验证（可暂用一次性脚本，不求完整）：
- **S1**：terminate + relaunch 后是否稳定回到同一根屏幕（缺陷 C）。
- **S2**：§4.2 `screen_key` 函数在同一逻辑页多次进入时是否稳定命中去重、不同页是否可区分（缺陷 B）。
- **S3**：`name`(accessibilityIdentifier) 在目标 App 的覆盖率（决定身份/元素匹配可靠度）。
- **产出**：spike 报告（命中率/失败样例），据此决定是否/如何微调 §4.1–§4.2，再进 Phase 1。

### Phase 1 — 设备层 `IOSDriver`（全走 WDA）
实现与 `ADBHelper` **同名同签名**的原语：`check_device` / `wait_for_idle`（§4.6）/ `get_current_screen`（对标 get_current_activity，返 bundleId+navTitle+tabSel）/ `tap` / `long_press` / `press_back`（§4.7）/ `scroll_to_position` / `dump_xml_quick`+`get_view_xml_fast`（`/source?format=xml` 落 view.xml）/ `screencap_bytes`+`take_screenshot`（§4.3 记录 scale）/ `grant_permissions`（§4.5）/ `restart`（terminate+launch）。默认 `shouldWaitForQuiescence=false`、snapshot 深度/超时、自动接受 alert 固化进默认值。

### Phase 2 — iOS 视图树解析层
出 iOS 版：`parse_bounds_center`（x/y/w/h→center，§4.3 换 pixels）、`get_clickable_elements`（§4.1 启发式，输出键对齐 Android）、`find_scrollable_containers`（type 白名单）、`screen_key` 布局模板哈希（§4.2 重设计后无 `page_signature`/`_extract_node_keys`）。离屏元素过滤（§4.3）。

### Phase 3 — 组装 `ios_parse_fast.py`
复用 `PageCrawler` 的 BFS/checkpoint/report，注入 `IOSDriver` + iOS 解析器。`argparse`：`--bundle-id` / `--output` / `--udid` / `--wda-url`。产物目录/文件名/meta.json 字段与 Android **逐字节对齐**。`page_id` 用 `page_%04d_<ScreenName>`（ScreenName 由 navTitle 或 tabSel 或 bundle 短名派生）。
> `PageCrawler` 若需小改以支持注入不同 driver/parser（而非硬引用 `ADBHelper`/静态方法），优先**只在 iOS 脚本内复制必要部分或做薄封装**，**不改动 `android_parse_fast.py`**（保 Android 零回归）。

### Phase 4 — SKILL 调度接入
- `hmos-ui-capture-crawl/SKILL.md`：增补 iOS 模式（入参、`ios_parse_fast.py` 用法、WDA 前置、真机授权缺口声明）。
- `hmos-batch-ui-align/SKILL.md` 步骤 3：增加 iOS/Android 分支 —— 检测源工程类型（iOS 有 `.xcodeproj`/`.xcworkspace`/`Info.plist`），选对应脚本；bundleId 从 `Info.plist`（`CFBundleIdentifier`）提取。

### Phase 5 — 端到端验证
拿一个 iOS 样例 App 跑全爬；核对 `page_NNNN_*` 目录、`index.json`、`report.html`、坐标叠加 golden test；确认下游「页面发现」能正常 Glob `page_*`。

---

## 6. 前置条件清单（全满足才算方案成立）

1. **不依赖 Activity 的稳健「屏幕身份」函数**，同时替代去重 + 导航自校验（§4.2）。
2. **坐标策略锁定**：点击 points，落盘 bounds/center 换 pixels（§4.3）。
3. **关闭 WDA quiescence**，自实现 source 稳定轮询 + 硬超时（§4.6）。
4. **接受并声明真机授权缺口**：模拟器全对齐、真机部分对齐（§4.5）。
5. **可点击启发式**：类型白名单 + hittable + accessible + 可见性（§4.1）。

---

## 7. 约束

- **不得修改** `android_parse_fast.py`（保 Android 零回归）。
- iOS `view.xml` 是 XCUI schema，与 uiautomator 不同：本方案只保证**抓取契约**（目录/文件/meta 字段）对齐；下游「逐页转换子代理」的 iOS→HarmonyOS UI 映射是**另一件事**，不在本方案范围。
- 未连设备/未起 WDA 时脚本应给出清晰报错并中止（对标 Android check_device 失败路径）。

---

## 8. Phase 0.5 Spike 实测结果（2026-07-04）

**环境**：macOS 26.4 + 完整 Xcode；iPhone 17 模拟器（iOS 26.5）；WebDriverAgent 15.1.1（appium-webdriveragent，用 `xcodebuild -scheme WebDriverAgentRunner ... test` 独立跑，模拟器内监听 `127.0.0.1:8100`，无需 iproxy）；目标 App = `com.apple.Preferences`（模拟器自带设置）。

### 8.1 WDA 端点标定（发现并修复 2 处阻断性 bug）

实测校准了 §3 能力映射表里两个与真实 WDA 15.x 不符的假设：

1. **`GET /source?format=xml` 返回 JSON 信封 `{"value":"<?xml …>"}`（XML 是转义字符串），不是裸 XML。** 原 `dump_xml_quick` 把响应体直接当 XML 返回 → `ET.fromstring` 在第 0 列的 `{` 处 `not well-formed` → 所有解析（clickable / scale / screen_key）失败、`view.xml` 存成 JSON 乱码、只采到 1 页。**修复**：`dump_xml_quick` 解 JSON 信封取 `value`（与 `/screenshot` 的 `{"value": base64}` 处理一致）。
2. **坐标点按端点是 `POST /wda/tap`（无 element-id 后缀）。** 原写法 `/wda/tap/0`（及 `/wda/tap/nil`）在 WDA 15.x 返 **HTTP 404** → 所有导航点击静默失败、只能停在根页。**修复**：改用 `/wda/tap`。其余端点（`/wda/touchAndHold`、`/wda/dragfromtoforduration`、`/wda/apps/launch`、`/wda/apps/terminate`、`/wda/activeAppInfo`）实测均正确返 200。

> 这两处离线 mock 因假设 `/source` 直出裸 XML、tap 路径前缀匹配而漏掉；离线验证 harness 已收紧为忠实复刻 WDA 响应（JSON 信封 + `/wda/tap` 精确匹配、`/wda/tap/0`→404），成为这两个 bug 的回归护栏。

### 8.2 修复后实测（14 页）

`--max-pages 15` 跑 Settings：**404=0、XML 解析失败=0**；`scale` 正确探测 **3.0x**（screenshot 1206px / root 402pt）；BFS 真正进入不同子页（通用/辅助功能/待机显示/搜索/相机/主屏幕/屏幕时间…），去重正常；`view.xml` 14/14 干净 XML；clickable 坐标 **548/557 (98.4%)** 落在截图像素内（余下为滚动折叠线下方内容，§4.3 已知启发式）；`meta.json`/`index.json`/`report.html` 契约与 Android 对齐。**结论：抓取管线在真机链路上有效。**

### 8.3 S1（terminate+relaunch 回根确定性）— **不可靠，确认为 §4.4/§4.8 局限**

Settings 冷启会**恢复上次界面**，且启动瞬间可能有系统 Alert（如"启用听写？"）浮在 SpringBoard 层上，污染初始 `root_screen_key` → `restart_to_root` 的 `screen_key` 自校验判「未回根」→ 深层页被剪（实测在若干页后触发 `[ERR] 无法回到根页面，跳过`）。关键观察：**`activeAppInfo` 报目标 App ≠ 目标 App 是可见最前层**（系统 Alert / SpringBoard 覆盖时仍报目标 bundleId），故"仅轮询前台化"不足以修复（已试验并回退）。真正修复需更强的根态判定 / 硬复位手段（模拟器 `simctl` 重置、URL scheme 回根、主动 dismiss 系统 Alert），列为后续。**当前覆盖率受此上限约束，非新增缺陷。**

### 8.4 S2 / S3

- **S2（`screen_key` 去重）**：有效——14 页无重复；`nav_title` 为空时退化用 tabSel + accId 集合 + 类型直方图仍可区分。
- **S3（accessibilityId 覆盖率）**：Settings 覆盖良好（`Apple账户`/`Siri`/`Dictate` 等均有 `name`）；个别 SwiftUI `NavigationStack` 页 `nav_title` 退化为 Swift mangled 类名 `_TtGC7SwiftUI32NavigationStackHosting`，仅致目录名不美观，`screen_key` 仍唯一有效（可选调优：mangled 名兜底改用 tabSel/bundle 短名）。
