# @ohos.measure (文本计算)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-measure


本模块提供文本宽度、高度等相关计算。

       - 本模块首批接口从API version 9开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


       - 该模块不支持在[UIAbility](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-app-ability-uiability)的文件声明处使用，即不能在UIAbility的生命周期中调用，需要在创建组件实例后使用。


       - 如需更多测算文本参数，建议使用图形对应测算接口[Paragraph](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-graphics-text#paragraph)接口。


       - 调用文本计算接口时，不建议同时使用[ApplicationContext.setFontSizeScale](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-inner-application-applicationcontext#applicationcontextsetfontsizescale13)设置应用字体大小缩放比例。为了确保时序的一致性，建议开发者自行监听字体缩放变化，以保证测算结果的准确性。


       - 在测算裁剪后的文本时，由于某些Unicode字符（如emoji）的码位长度大于1，直接按字符串长度裁剪会导致不准确的结果。建议基于Unicode码点进行迭代处理，避免错误截断字符，确保测算结果准确。


#### 导入模块


```typescript
import { MeasureText } from '@kit.ArkUI';
```


#### MeasureOptions


被计算文本属性。


**元服务API：** 从API version 12开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.ArkUI.ArkUI.Full


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| textContent | string | [Resource](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-types#resource) | 否 | 否 | 设置被计算文本内容。 |
| constraintWidth10+ | number | string | [Resource](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-types#resource) | 否 | 是 | 设置被计算文本布局宽度。          **说明：**          默认单位为vp，不支持设置百分比字符串。若不设置，则文本SizeOptions宽度为单行布局所占最大宽度值，若设置则为设置值。 |
| fontSize | number | string | [Resource](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-types#resource) | 否 | 是 | 设置被计算文本字体大小，fontSize为number类型时，使用vp单位。          默认值：16          **说明：**          不支持设置百分比字符串。          从API version 12开始，fontSize为number类型时，使用fp单位。 |
| fontStyle | number | [FontStyle](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#fontstyle) | 否 | 是 | 设置被计算文本字体样式。          默认值：FontStyle.Normal          number类型取值范围为[0,1]，取值间隔为1，依次对应FontStyle中的枚举值。 |
| fontWeight | number | string | [FontWeight](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#fontweight) | 否 | 是 | 设置被计算文本的字体粗细，number类型取值[100, 900]，取值间隔为100，默认为400，取值越大，字体越粗。string类型仅支持number类型取值的字符串形式，例如"400"，以及"bold"、"bolder"、"lighter"、"regular"、"medium"，分别对应FontWeight中相应的枚举值。          默认值：FontWeight.Normal |
| fontFamily | string | [Resource](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-types#resource) | 否 | 是 | 设置被计算文本字体列表。默认字体'HarmonyOS Sans'，且当前只支持这种字体。 |
| letterSpacing | number | string | 否 | 是 | 设置被计算文本字符间距。          默认值：0 |
| textAlign10+ | number | [TextAlign](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#textalign) | 否 | 是 | 设置被计算文本水平方向的对齐方式。          默认值：TextAlign.Start          number类型取值范围为[0,3]，取值间隔为1，依次对应TextAlign中的枚举值。 |
| overflow10+ | number | [TextOverflow](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#textoverflow) | 否 | 是 | 设置被计算文本超长时的截断方式。          默认值：1          number类型取值范围为[0,3]，取值间隔为1，依次对应TextOverflow中的枚举值。 |
| maxLines10+ | number | 否 | 是 | 设置被计算文本最大行数。          取值范围：[0, INT32_MAX] |
| lineHeight10+ | number | string | [Resource](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-types#resource) | 否 | 是 | 设置被计算文本行高。 |
| baselineOffset10+ | number | string | 否 | 是 | 设置被计算文本基线的偏移量。          默认值：0 |
| textCase10+ | number | [TextCase](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#textcase) | 否 | 是 | 设置被计算文本大小写。          默认值：TextCase.Normal          number类型取值范围为[0,2]，取值间隔为1，依次对应TextCase中的枚举值。 |
| textIndent11+ | number | string | 否 | 是 | 设置首行文本缩进，默认值为0。 |
| wordBreak11+ | [WordBreak](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-appendix-enums#wordbreak11) | 否 | 是 | 设置断行规则。          默认值：WordBreak.BREAK_WORD          **说明：**          WordBreak.BREAK_ALL与{overflow: TextOverflow.Ellipsis}，maxLines组合使用可实现英文单词按字母截断，超出部分以省略号显示。 |