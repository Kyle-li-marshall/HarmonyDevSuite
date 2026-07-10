# 组件目录

> **领域**:组件基础 | **何时加载**:写组件代码前查属性/枚举值,或需要选择组件、查构造器陷阱、子节点约束时

本目录是**自包含的组件知识库**。Agent 写组件代码前应先查本目录,不得凭记忆编写。

## 文件导航

| 需要查询 | 读取文件 | 内容 |
|---|---|---|
| 组件选择、子节点约束、构造器陷阱、枚举易错 | `overview.md` | 组件选择决策 + C1-C3 子节点约束 + 构造器签名陷阱 + 属性不存在速查 + 枚举易错表 |
| 枚举值全表 + 易错枚举名 | `enums.md` | 所有枚举类型(布局/组件/手势/动画/效果) |
| 布局容器属性 | `layout.md` | Row/Column/Flex/List/ListItem/ListItemGroup/Grid/GridRow/GridCol/WaterFlow/Scroll/Tabs/TabContent/Swiper/Stack/RelativeContainer/SideBarContainer/Panel/Refresh/Badge/Counter/AlphabetIndexer |
| 基础组件属性 | `basic.md` | Text/Span/ImageSpan/SymbolSpan/TextInput/TextArea/Button/Image/Slider/Toggle/Radio/Checkbox/CheckboxGroup/Progress/Rating/LoadingProgress/Search/Select/Divider/Blank/RichEditor |

## 使用规则

1. **写属性前先查**:不确定属性名或枚举值时,先 Read 对应卡片,不要凭记忆猜
2. **枚举值必查**:ArkUI 枚举不能写字符串(如 ❌ `'auto'`,必须 ✅ `BarState.Auto`),查 `enums.md` 确认
3. **写容器子组件前**:查 `overview.md` C1-C3 子节点约束
