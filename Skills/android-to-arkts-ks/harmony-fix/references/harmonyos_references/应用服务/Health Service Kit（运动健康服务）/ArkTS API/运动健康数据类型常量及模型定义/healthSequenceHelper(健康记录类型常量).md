# healthSequenceHelper(健康记录类型常量)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthsequencehelper


本模块提供健康记录数据类型常量及数据模型。


**起始版本：** 5.0.0(12)


#### 导入模块


```typescript
import { healthStore } from '@kit.HealthServiceKit';
```

此模块为healthStore子模块，需通过healthStore.healthSequenceHelper方式使用。


#### sleepRecord


夜间睡眠数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| DATA_TYPE | [healthStore.DataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section136147472298) | 夜间睡眠数据类型。 |


#### Model


type Model = healthModels.SleepRecord


夜间睡眠健康记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.SleepRecord](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section84904481925) | 夜间睡眠健康记录数据模型。 |


#### Fields


type Fields = healthFields.Sleep


夜间睡眠健康记录数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.Sleep](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11560114121214) | 夜间睡眠健康记录数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SleepDetail


睡眠详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SleepDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16105838111514) | 睡眠详情数据字段列表。 |


#### sleepNapRecord


零星小睡数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| DATA_TYPE | [healthStore.DataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section136147472298) | 零星小睡数据类型。 |


#### Model


type Model = healthModels.SleepNapRecord


零星小睡健康记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.SleepNapRecord](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1247085812019) | 零星小睡健康记录数据模型。 |


#### Fields


type Fields = healthFields.SleepNap


零星小睡健康记录数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SleepNap](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section149051398168) | 零星小睡健康记录数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SleepDetail


睡眠详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SleepDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16105838111514) | 睡眠详情数据字段列表。 |