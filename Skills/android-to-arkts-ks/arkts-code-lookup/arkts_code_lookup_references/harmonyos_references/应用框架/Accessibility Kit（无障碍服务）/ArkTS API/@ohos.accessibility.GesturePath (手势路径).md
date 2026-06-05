# @ohos.accessibility.GesturePath (手势路径)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility-gesturepath


GesturePath表示手势路径信息。


本模块用于创建辅助功能注入手势所需的手势路径信息。

- 本模块首批接口从API version 9开始支持，后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { GesturePath } from '@kit.AccessibilityKit';
```


#### GesturePath


表示手势路径信息。


**系统能力**：SystemCapability.BarrierFree.Accessibility.Core


#### 属性


| 名称 | 类型 | 只读 | 可选 | 说明 |
| --- | --- | --- | --- | --- |
| points | Array<[GesturePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-accessibility-gesturepoint#gesturepoint)> | 否 | 否 | 手势触摸点。 |
| durationTime | number | 否 | 否 | 手势总耗时，单位为毫秒。 |

