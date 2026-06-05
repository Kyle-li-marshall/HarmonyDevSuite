# exerciseSequenceHelper(锻炼记录类型常量)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-exercisedequencehelper


本模块提供锻炼记录数据类型常量及数据模型。


**起始版本：** 5.0.0(12)


#### 导入模块


```typescript
import { healthStore } from '@kit.HealthServiceKit';
```

此模块为healthStore子模块，需通过healthStore.exerciseSequenceHelper方式使用。


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| DATA_TYPE | [healthStore.DataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section136147472298) | 锻炼记录数据类型。 |


#### adventures


户外探险数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 户外探险子数据类型。 |


#### Model


type Model = healthModels.Adventures


户外探险锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Adventures](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section5912123017383) | 户外探险锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.AdventuresSummary


户外探险统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.AdventuresSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1679513731311) | 户外探险统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.AdventuresDetail


户外探险详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.AdventuresDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16124059161013) | 户外探险详情数据字段列表。 |


#### basketball


篮球数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 篮球子数据类型。 |


#### Model


type Model = healthModels.Basketball


篮球锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Basketball](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section16204164214412) | 篮球锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.BasketballSummary


篮球统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BasketballSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section10673222193111) | 篮球统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.BasketballDetail


篮球详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BasketballDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1351703362917) | 篮球详情数据字段列表。 |


#### biathlon


冬季两项数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 冬季两项子数据类型。 |


#### Model


type Model = healthModels.Biathlon


冬季两项锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Biathlon](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1715555112715) | 冬季两项锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.BiathlonSummary


冬季两项统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BiathlonSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section17960123155119) | 冬季两项统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.BiathlonDetail


冬季两项详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BiathlonDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16793944164419) | 冬季两项详情数据字段列表。 |


#### bmx


BMX自行车数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | BMX自行车子数据类型。 |


#### Model


type Model = healthModels.Bmx


BMX自行车锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Bmx](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section20670154703217) | BMX自行车锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.CyclingSummary


BMX自行车统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411) | BMX自行车统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.CyclingDetail


BMX自行车详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238) | BMX自行车详情数据字段列表。 |


#### breathHoldingTest


闭气测试数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 闭气测试子数据类型。 |


#### Model


type Model = healthModels.BreathHoldingTest


闭气测试锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.BreathHoldingTest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section52914233513) | 闭气测试锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.BreathHoldingTestSummary


闭气测试统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BreathHoldingTestSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section12738114515162) | 闭气测试统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.BreathHoldingTestDetail


闭气测试详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BreathHoldingTestDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section187211129175913) | 闭气测试详情数据字段列表。 |


#### breathHoldingTrain


闭气训练数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 闭气训练子数据类型。 |


#### Model


type Model = healthModels.BreathHoldingTrain


闭气训练锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.BreathHoldingTrain](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section13965369396) | 闭气训练锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.BreathHoldingTrainSummary


闭气训练统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BreathHoldingTrainSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section12107151151615) | 闭气训练统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.BreathHoldingTrainDetail


闭气训练详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.BreathHoldingTrainDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1169317427910) | 闭气训练详情数据字段列表。 |


#### cycling


户外骑行数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 户外骑行子数据类型。 |


#### Model


type Model = healthModels.Cycling


户外骑行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Cycling](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section71644353174) | 户外骑行锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.CyclingSummary


户外骑行统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411) | 户外骑行统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.CyclingDetail


户外骑行详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238) | 户外骑行详情数据字段列表。 |


#### diving


自由潜水数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 自由潜水子数据类型。 |


#### Model


type Model = healthModels.Diving


自由潜水锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Diving](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section556511419444) | 自由潜水锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.DivingSummary


自由潜水统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.DivingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section9861815141011) | 自由潜水统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.DivingDetail


自由潜水详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.DivingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section3831317111117) | 自由潜水详情数据字段列表。 |


#### elliptical


椭圆机数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 椭圆机子数据类型。 |


#### Model


type Model = healthModels.Elliptical


椭圆机锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Elliptical](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section93801745134518) | 椭圆机锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.EllipticalSummary


椭圆机统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.EllipticalSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section161641514131415) | 椭圆机统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.EllipticalDetail


椭圆机详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.EllipticalDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section593118391380) | 椭圆机详情数据字段列表。 |


#### golfCourseModel


高尔夫场地模式数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 高尔夫场地模式子数据类型。 |


#### Model


type Model = healthModels.GolfCourseModel


高尔夫场地模式锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.GolfCourseModel](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section341241412472) | 高尔夫场地模式锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.GolfCourseModelSummary


高尔夫场地模式统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.GolfCourseModelSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section639182623118) | 高尔夫场地模式统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.GolfCourseModelDetail


高尔夫场地模式详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.GolfCourseModelDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section2652134511912) | 高尔夫场地模式详情数据字段列表。 |


#### golfPractice


高尔夫练习场模式数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 高尔夫练习场模式子数据类型。 |


#### Model


type Model = healthModels.GolfPractice


高尔夫练习场模式锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.GolfPractice](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1214317594487) | 高尔夫练习场模式锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.GolfPracticeSummary


高尔夫练习场模式统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.GolfPracticeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section10209195013439) | 高尔夫练习场模式统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.GolfPracticeDetail


高尔夫练习场模式详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.GolfPracticeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16417153619382) | 高尔夫练习场模式详情数据字段列表。 |


#### hiking


徒步数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 徒步子数据类型。 |


#### Model


type Model = healthModels.Hiking


徒步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Hiking](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1310632985518) | 徒步锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.WalkingSummary


徒步统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411) | 徒步统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.WalkingDetail


徒步详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319) | 徒步详情数据字段列表。 |


#### indoorCycling


室内骑行数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 室内骑行子数据类型。 |


#### Model


type Model = healthModels.IndoorCycling


室内骑行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.IndoorCycling](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section2092610616566) | 室内骑行锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.CyclingSummary


室内骑行统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411) | 室内骑行统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.CyclingDetail


室内骑行详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238) | 室内骑行详情数据字段列表。 |


#### indoorRunning


室内跑步数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 室内跑步子数据类型。 |


#### Model


type Model = healthModels.IndoorRunning


室内跑步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.IndoorRunning](#section202971045133710) | 室内跑步锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.RunningSummary


室内跑步统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011) | 室内跑步统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.RunningDetail


室内跑步详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019) | 室内跑步详情数据字段列表。 |


#### indoorWalking


室内步行数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 室内步行子数据类型。 |


#### Model


type Model = healthModels.IndoorWalking


室内步行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.IndoorWalking](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section7181127175820) | 室内步行锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.WalkingSummary


室内步行统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411) | 室内步行统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.WalkingDetail


室内步行详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319) | 室内步行详情数据字段列表。 |


#### jumpingRope


跳绳数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 跳绳子数据类型。 |


#### Model


type Model = healthModels.JumpingRope


跳绳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.JumpingRope](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section15172204615820) | 跳绳锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.JumpingRopeSummary


跳绳统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.JumpingRopeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1247995013914) | 跳绳统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.JumpingRopeDetail


跳绳详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.JumpingRopeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section54772508914) | 跳绳详情数据字段列表。 |


#### mountainHike


登山数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 登山子数据类型。 |


#### Model


type Model = healthModels.MountainHike


登山锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.MountainHike](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section12865212539) | 登山锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.MountainHikeSummary


登山统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.MountainHikeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section173151241607) | 登山统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.MountainHikeDetail


登山详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.MountainHikeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section74201810185820) | 登山详情数据字段列表。 |


#### openWaterSwim


开放水域游泳数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 开放水域游泳子数据类型。 |


#### Model


type Model = healthModels.OpenWaterSwim


开放水域游泳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.OpenWaterSwim](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section5956164395412) | 开放水域游泳锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.OpenWaterSwimSummary


开放水域游泳统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.OpenWaterSwimSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section6757113111619) | 开放水域游泳统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.OpenWaterSwimDetail


开放水域游泳详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.OpenWaterSwimDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1658118501949) | 开放水域游泳详情数据字段列表。 |


#### poolSwim


泳池游泳数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 泳池游泳子数据类型。 |


#### Model


type Model = healthModels.PoolSwim


泳池游泳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.PoolSwim](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section106651827125815) | 泳池游泳锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.PoolSwimSummary


泳池游泳统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.PoolSwimSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section542225431315) | 泳池游泳统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.PoolSwimDetail


泳池游泳详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.PoolSwimDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11261159108) | 泳池游泳详情数据字段列表。 |


#### rower


划船机数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 划船机子数据类型。 |


#### Model


type Model = healthModels.Rower


划船机锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Rower](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section17314149114) | 划船机锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.RowerSummary


划船机统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RowerSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1604202162518) | 划船机统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.RowerDetail


划船机详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RowerDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section958022142216) | 划船机详情数据字段列表。 |


#### rowing


赛艇数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 赛艇子数据类型。 |


#### Model


type Model = healthModels.Rowing


赛艇锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Rowing](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section383331015218) | 赛艇锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.RowingSummary


赛艇统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RowingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section653019515312) | 赛艇统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.RowingDetail


赛艇详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RowingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section4348954172819) | 赛艇详情数据字段列表。 |


#### running


户外跑步数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 户外跑步子数据类型。 |


#### Model


type Model = healthModels.Running


户外跑步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Running](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1630110141015) | 户外跑步锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.RunningSummary


户外跑步统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011) | 户外跑步统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.RunningDetail


户外跑步详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019) | 户外跑步详情数据字段列表。 |


#### scubaDiving


水肺潜水数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 水肺潜水子数据类型。 |


#### Model


type Model = healthModels.ScubaDiving


水肺潜水锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.ScubaDiving](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section1034819231535) | 水肺潜水锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.ScubaDivingSummary


水肺潜水统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.ScubaDivingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section318411033320) | 水肺潜水统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.ScubaDivingDetail


水肺潜水详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.ScubaDivingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section989110199238) | 水肺潜水详情数据字段列表。 |


#### skiing


滑雪数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 滑雪子数据类型。 |


#### Model


type Model = healthModels.Skiing


滑雪锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Skiing](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section10217328948) | 滑雪锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.SkiingSummary


滑雪统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SkiingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section37524095920) | 滑雪统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SkiingDetail


滑雪详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SkiingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1119141665514) | 滑雪详情数据字段列表。 |


#### sled


滑雪橇数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 滑雪橇子数据类型。 |


#### Model


type Model = healthModels.Sled


滑雪橇锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Sled](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section93528422717) | 滑雪橇锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.SledSummary


滑雪橇统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SledSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1652592714511) | 滑雪橇统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SledDetail


滑雪橇详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SledDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section14520143010413) | 滑雪橇详情数据字段列表。 |


#### snowboarding


单板滑雪数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 单板滑雪子数据类型。 |


#### Model


type Model = healthModels.Snowboarding


单板滑雪锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Snowboarding](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section11299813920) | 单板滑雪锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.SnowboardingSummary


单板滑雪统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SnowboardingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section41271158985) | 单板滑雪统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SnowboardingDetail


单板滑雪详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SnowboardingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1593115514711) | 单板滑雪详情数据字段列表。 |


#### spinning


动感单车数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 动感单车子数据类型。 |


#### Model


type Model = healthModels.Spinning


动感单车锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Spinning](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section8510164615314) | 动感单车锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.CyclingSummary


动感单车统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411) | 动感单车统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.CyclingDetail


动感单车详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238) | 动感单车详情数据字段列表。 |


#### sports


其他运动数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| AEROBICS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 健美操 |
| AIR_WALKER | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 漫步机 |
| ARCHERY | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 射箭 |
| BADMINTON | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 羽毛球 |
| BALLET | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 芭蕾舞 |
| BASEBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 棒球 |
| BEACH_SOCCER | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 沙滩足球 |
| BEACH_VOLLEYBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 沙滩排球 |
| BELLY_DANCE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 肚皮舞 |
| BODY_COMBAT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 搏击操 |
| BOWLING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 保龄球 |
| BOXING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 拳击 |
| BUNGEE_JUMPING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 蹦极 |
| CANOEING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 皮划艇 |
| CORE_TRAINING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 核心训练 |
| CRICKET | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 板球 |
| CROSS_COUNTRY_SKIING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 越野滑雪 |
| CROSS_FIT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | Cross fit |
| CURLING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 冰壶 |
| DANCE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 舞蹈 |
| DARTS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 飞镖 |
| DODGE_BALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 躲避球 |
| DRAGON_BOAT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 龙舟 |
| DRIFTING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 漂流 |
| ESPORTS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 电子竞技 |
| FENCING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 击剑 |
| FISHING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 钓鱼 |
| FREE_SPARRING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 自由搏击 |
| FREE_TRAINING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 自由训练 |
| FRISBEE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 飞盘 |
| FUNCTIONAL_TRAINING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 功能性训练 |
| GATEBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 门球 |
| HANDBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 手球 |
| HIIT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | HIIT |
| HOCKEY | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 曲棍球 |
| HORSE_RIDING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 骑马 |
| HULA_HOOP | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 呼啦圈 |
| HUNTING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 对战游戏 |
| ICE_HOCKEY | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 冰球 |
| JAZZ_DANCE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 爵士舞 |
| KARATE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 空手道 |
| KENDO | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 剑道 |
| KITE_FLYING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 放风筝 |
| LATIN_DANCE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 拉丁舞 |
| MARTIAL_ARTS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 武术 |
| MOTORBOAT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 摩托艇 |
| OBSTACLE_RACE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 障碍赛 |
| ORIENTEERING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 定向越野 |
| PADEL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 笼式网球 |
| PARACHUTE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 跳伞 |
| PARALLEL_BARS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 双杠 |
| PARKOUR | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 跑酷 |
| PHYSICAL_TRAINING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 体能训练 |
| PILATES | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 普拉提 |
| PLAYGROUND_RACE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 操场赛跑 |
| PLAZA_DANCING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 广场舞 |
| POOL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 台球 |
| RACING_CAR | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 赛车 |
| ROCK_CLIMBING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 攀岩 |
| ROLLER_SKATING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 轮滑 |
| RUGBY | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 橄榄球 |
| SAILBOAT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 帆船 |
| SENSE_SPORT | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 体感运动 |
| SEPAKTAKRAW | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 藤球 |
| SHUTTLECOCK | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 毽球 |
| SINGLE_BAR | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 单杠 |
| SKATEBOARD | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 滑板 |
| SKATING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 滑冰 |
| SNOWMOBILE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 雪地摩托 |
| SOCCER | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 足球 |
| SOFTBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 垒球 |
| SQUASH | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 壁球 |
| STAIR_CLIMBING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 爬楼 |
| STEPPER | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 踏步机 |
| STREET_DANCE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 街舞 |
| STRENGTH_TRAINING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 力量训练 |
| SUP | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 桨板冲浪 |
| SURFING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 冲浪 |
| SWINGING | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 秋千 |
| TABLE_TENNIS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 乒乓球 |
| TAEKWONDO | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 跆拳道 |
| TAI_CHI | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 太极拳 |
| TENNIS | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 网球 |
| TRIATHLON | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 铁人三项 |
| TUG_OF_WAR | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 拔河 |
| VOLLEYBALL | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 排球 |
| YOGA | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 瑜伽 |


#### Model


type Model = healthModels.Sports


通用锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Sports](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section284762314290) | 通用锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.SportsSummary


通用统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SportsSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section15586141212712) | 通用统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.SportsDetail


通用详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.SportsDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section758116127273) | 通用详情数据字段列表。 |


#### trailRunning


越野跑数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 越野跑子数据类型。 |


#### Model


type Model = healthModels.TrailRunning


越野跑锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.TrailRunning](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section122681430352) | 越野跑锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.RunningSummary


越野跑统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011) | 越野跑统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.RunningDetail


越野跑详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019) | 越野跑详情数据字段列表。 |


#### walking


户外步行数据类型常量及数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


#### 常量


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 名称 | 类型 | 说明 |
| --- | --- | --- |
| EXERCISE_TYPE | [healthStore.SubDataType](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#zh-cn_topic_0000001768344397_section1928718141247) | 户外步行子数据类型。 |


#### Model


type Model = healthModels.Walking


户外步行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthModels.Walking](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels#section2986141662) | 户外步行锻炼记录数据模型。 |


#### SummaryFields


type SummaryFields = healthFields.WalkingSummary


户外步行统计数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411) | 户外步行统计数据字段列表。 |


#### DetailFields


type DetailFields = healthFields.WalkingDetail


户外步行详情数据字段列表。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319) | 户外步行详情数据字段列表。 |