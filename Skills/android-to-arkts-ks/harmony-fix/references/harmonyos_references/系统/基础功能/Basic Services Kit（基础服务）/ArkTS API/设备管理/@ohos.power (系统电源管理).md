# @ohos.power (系统电源管理)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-power


该模块主要提供重启、关机、查询屏幕状态等接口。开发者可以使用该模块的接口获取设备的活动状态、电源模式、亮灭屏状态等。

本模块首批接口从API version 7开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import {power} from '@kit.BasicServicesKit';
```


#### power.isActive9+


isActive(): boolean


检测当前设备是否处于活动状态。


- 有屏的设备亮屏时为活动状态，熄屏时为非活动状态。
- 无屏的设备非休眠时为活动状态，休眠时为非活动状态。


**系统能力：** SystemCapability.PowerManager.PowerManager.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| boolean | 活动状态返回true，非活动状态返回false。 |


**示例：**


```typescript
let isActive = power.isActive();
console.info('power is active: ' + isActive);
```


#### power.getPowerMode9+


getPowerMode(): DevicePowerMode


获取当前设备的电源模式。


**系统能力：** SystemCapability.PowerManager.PowerManager.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| [DevicePowerMode](#devicepowermode9) | 电源模式。 |


**示例：**


```typescript
let mode = power.getPowerMode();
console.info('power mode: ' + mode);
```


#### power.isStandby10+


isStandby(): boolean


检测当前设备是否进入待机低功耗续航模式。


**系统能力：** SystemCapability.PowerManager.PowerManager.Core


**返回值：**


| 类型 | 说明 |
| --- | --- |
| boolean | 进入待机模式返回true，否则返回false。 |


**错误码：**


以下错误码的详细介绍请参见[系统电源管理错误码](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/errorcode-power)。


| 错误码ID | 错误信息 |
| --- | --- |
| 4900101 | Failed to connect to the service. |


**示例：**


```typescript
try {
    let isStandby = power.isStandby();
    console.info('device is in standby: ' + isStandby);
} catch(err) {
    console.error('check isStandby failed, err: ' + err);
}
```


#### DevicePowerMode9+


表示电源模式的枚举值。


**系统能力：** SystemCapability.PowerManager.PowerManager.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| MODE_NORMAL | 600 | 表示标准模式，默认值。 |
| MODE_POWER_SAVE | 601 | 表示省电模式。 |
| MODE_PERFORMANCE | 602 | 表示性能模式。 |
| MODE_EXTREME_POWER_SAVE | 603 | 表示超级省电模式。 |
| MODE_CUSTOM_POWER_SAVE20+ | 650 | 表示自定义省电模式。 |


#### PowerKeyFilteringStrategy21+


表示电源键过滤策略。


**系统能力：** SystemCapability.PowerManager.PowerManager.Core


| 名称 | 值 | 说明 |
| --- | --- | --- |
| DISABLE_LONG_PRESS_FILTERING | 0 | 表示不使能电源键过滤策略，默认值。 |
| LONG_PRESS_FILTERING_ONCE | 1 | 表示仅过滤当前电源键长按事件，下一次不过滤。 |