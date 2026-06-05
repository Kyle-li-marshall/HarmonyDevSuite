# healthModels(运动健康数据模型)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthmodels


本模块提供运动健康数据模型。


**起始版本：** 5.0.0(12)


#### 导入模块


```typescript
import { healthStore } from '@kit.HealthServiceKit';
```

此模块为healthStore子模块，需通过healthStore.healthModels方式使用。


#### Adventures


type Adventures = healthStore.ExerciseSequence<healthFields.AdventuresSummary, healthFields.AdventuresDetail>


户外探险锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.AdventuresSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1679513731311), [healthFields.AdventuresDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16124059161013)> | 户外探险锻炼记录数据模型。 |


#### Basketball


type Basketball = healthStore.ExerciseSequence<healthFields.BasketballSummary, healthFields.BasketballDetail>


篮球锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.BasketballSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section10673222193111), [healthFields.BasketballDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1351703362917)> | 篮球锻炼记录数据模型。 |


#### Biathlon


type Biathlon = healthStore.ExerciseSequence<healthFields.BiathlonSummary, healthFields.BiathlonDetail>


冬季两项锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.BiathlonSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section17960123155119), [healthFields.BiathlonDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16793944164419)> | 冬季两项锻炼记录数据模型。 |


#### BloodOxygenSaturation


type BloodOxygenSaturation = healthStore.SamplePoint<healthFields.BloodOxygenSaturation>


血氧采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.BloodOxygenSaturation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section445762631310)> | 血氧采样数据模型。 |


#### BloodOxygenSaturationAggregateRequest


type BloodOxygenSaturationAggregateRequest = healthStore.AggregateRequest<healthFields.BloodOxygenSaturationAggregation>


血氧采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.BloodOxygenSaturationAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1669661225716)> | 血氧采样数据聚合统计请求模型。 |


#### BloodOxygenSaturationAggregateResult


type BloodOxygenSaturationAggregateResult = healthStore.AggregateResult<healthFields.BloodOxygenSaturationAggregation>


血氧聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.BloodOxygenSaturationAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1669661225716)> | 血氧聚合结果数据模型。 |


#### BloodPressure


type BloodPressure = healthStore.SamplePoint<healthFields.BloodPressure>


血压采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.BloodPressure](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section757514113583)> | 血压采样数据模型。 |


#### Bmx


type Bmx = healthStore.ExerciseSequence<healthFields.CyclingSummary, healthFields.CyclingDetail>


BMX自行车锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411), [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238)> | BMX自行车锻炼记录数据模型。 |


#### BodyTemperature


type BodyTemperature = healthStore.SamplePoint<healthFields.BodyTemperature>


体温采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.BodyTemperature](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section169357517159)> | 体温采样数据模型。 |


#### BodyTemperatureAggregateRequest


type BodyTemperatureAggregateRequest = healthStore.AggregateRequest<healthFields.BodyTemperatureAggregation>


体温采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.BodyTemperatureAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section0126118114915)> | 体温采样数据聚合统计请求模型。 |


#### BodyTemperatureAggregateResult


type BodyTemperatureAggregateResult = healthStore.AggregateResult<healthFields.BodyTemperatureAggregation>


体温聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.BodyTemperatureAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section0126118114915)> | 体温聚合结果数据模型。 |


#### BreathHoldingTest


type BreathHoldingTest = healthStore.ExerciseSequence<healthFields.BreathHoldingTestSummary, healthFields.BreathHoldingTestDetail>


闭气测试锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.BreathHoldingTestSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section12738114515162), [healthFields.BreathHoldingTestDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section187211129175913)> | 闭气测试锻炼记录数据模型。 |


#### BreathHoldingTrain


type BreathHoldingTrain = healthStore.ExerciseSequence<healthFields.BreathHoldingTrainSummary, healthFields.BreathHoldingTrainDetail>


闭气训练锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.BreathHoldingTrainSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section12107151151615), [healthFields.BreathHoldingTrainDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1169317427910)> | 闭气训练锻炼记录数据模型。 |


#### Cycling


type Cycling = healthStore.ExerciseSequence<healthFields.CyclingSummary, healthFields.CyclingDetail>


户外骑行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411), [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238)> | 户外骑行锻炼记录数据模型。 |


#### DailyActivities


type DailyActivities = healthStore.SamplePoint<healthFields.DailyActivities>


日常活动采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.DailyActivities](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#zh-cn_topic_0000001768344397_section19505904120)> | 日常活动采样数据模型。 |


#### DailyActivitiesAggregateRequest


type DailyActivitiesAggregateRequest = healthStore.AggregateRequest<healthFields.DailyActivitiesAggregation>


日常活动采样数据聚合统计请求模型。


**元服务API**：从版本5.0.0(12)开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.DailyActivitiesAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section21520371218)> | 日常活动采样数据聚合统计请求模型。 |


#### DailyActivitiesAggregateResult


type DailyActivitiesAggregateResult = healthStore.AggregateResult<healthFields.DailyActivitiesAggregation>


日常活动聚合结果数据模型。


**元服务API：** 从版本5.0.0(12)开始，该接口支持在元服务中使用。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.DailyActivitiesAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section21520371218)> | 日常活动聚合结果数据模型。 |


#### Diving


type Diving = healthStore.ExerciseSequence<healthFields.DivingSummary, healthFields.DivingDetail>


自由潜水锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.DivingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section9861815141011), [healthFields.DivingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section3831317111117)> | 自由潜水锻炼记录数据模型。 |


#### Elliptical


type Elliptical = healthStore.ExerciseSequence<healthFields.EllipticalSummary, healthFields.EllipticalDetail>


椭圆机锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.EllipticalSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section161641514131415), [healthFields.EllipticalDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section593118391380)> | 椭圆机锻炼记录数据模型。 |


#### Emotion


type Emotion = healthStore.SamplePoint<healthFields.Emotion>


情绪采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.1.0(18)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.Emotion](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section19971754101817)> | 情绪采样数据模型。 |


#### GolfCourseModel


type GolfCourseModel = healthStore.ExerciseSequence<healthFields.GolfCourseModelSummary, healthFields.GolfCourseModelDetail>


高尔夫场地模式锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.GolfCourseModelSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section639182623118), [healthFields.GolfCourseModelDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section2652134511912)> | 高尔夫场地模式锻炼记录数据模型。 |


#### GolfPractice


type GolfPractice = healthStore.ExerciseSequence<healthFields.GolfPracticeSummary, healthFields.GolfPracticeDetail>


高尔夫练习场模式锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.GolfPracticeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section10209195013439), [healthFields.GolfPracticeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16417153619382)> | 高尔夫练习场模式锻炼记录数据模型。 |


#### HeartRate


type HeartRate = healthStore.SamplePoint<healthFields.HeartRate>


动态心率采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.HeartRate](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section370919372088)> | 动态心率采样数据模型。 |


#### HeartRateAggregateRequest


type HeartRateAggregateRequest = healthStore.AggregateRequest<healthFields.HeartRateAggregation>


动态心率采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.HeartRateAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16703114311507)> | 动态心率采样数据聚合统计请求模型。 |


#### HeartRateAggregateResult


type HeartRateAggregateResult = healthStore.AggregateResult<healthFields.HeartRateAggregation>


动态心率聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.HeartRateAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16703114311507)> | 动态心率聚合结果数据模型。 |


#### HeartRateVariability


type HeartRateVariability = healthStore.SamplePoint<healthFields.HeartRateVariability>


心率变异性采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.1.0(18)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.HeartRateVariability](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section19727135714284)> | 心率变异性采样数据模型。 |


#### Height


type Height = healthStore.SamplePoint<healthFields.Height>


身高采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.Height](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8653722114617)> | 身高采样数据模型。 |


#### Hiking


type Hiking = healthStore.ExerciseSequence<healthFields.WalkingSummary, healthFields.WalkingDetail>


徒步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411), [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319)> | 徒步锻炼记录数据模型。 |


#### IndoorCycling


type IndoorCycling = healthStore.ExerciseSequence<healthFields.CyclingSummary, healthFields.CyclingDetail>


室内单车锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411), [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238)> | 室内单车锻炼记录数据模型。 |


#### IndoorRunning


type IndoorRunning = healthStore.ExerciseSequence<healthFields.RunningSummary, healthFields.RunningDetail>


室内跑步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011), [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019)> | 室内跑步锻炼记录数据模型。 |


#### IndoorWalking


type IndoorWalking = healthStore.ExerciseSequence<healthFields.WalkingSummary, healthFields.WalkingDetail>


室内步行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411), [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319)> | 室内步行锻炼记录数据模型。 |


#### JumpingRope


type JumpingRope = healthStore.ExerciseSequence<healthFields.JumpingRopeSummary, healthFields.JumpingRopeDetail>


跳绳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.JumpingRopeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1247995013914), [healthFields.JumpingRopeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section54772508914)> | 跳绳锻炼记录数据模型。 |


#### MountainHike


type MountainHike = healthStore.ExerciseSequence<healthFields.MountainHikeSummary, healthFields.MountainHikeDetail>


登山锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.MountainHikeSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section173151241607), [healthFields.MountainHikeDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section74201810185820)> | 登山锻炼记录数据模型。 |


#### OpenWaterSwim


type OpenWaterSwim = healthStore.ExerciseSequence<healthFields.OpenWaterSwimSummary, healthFields.OpenWaterSwimDetail>


开放水域游泳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.OpenWaterSwimSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section6757113111619), [healthFields.OpenWaterSwimDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1658118501949)> | 开放水域游泳锻炼记录数据模型。 |


#### PoolSwim


type PoolSwim = healthStore.ExerciseSequence<healthFields.PoolSwimSummary, healthFields.PoolSwimDetail>


泳池游泳锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.PoolSwimSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section542225431315), [healthFields.PoolSwimDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11261159108)> | 泳池游泳锻炼记录数据模型。 |


#### RestingHeartRate


type RestingHeartRate = healthStore.SamplePoint<healthFields.RestingHeartRate>


静息心率采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.RestingHeartRate](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section126714462018)> | 静息心率采样数据模型。 |


#### RestingHeartRateAggregateRequest


type RestingHeartRateAggregateRequest = healthStore.AggregateRequest<healthFields.RestingHeartRateAggregation>


静息心率采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.RestingHeartRateAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11821829192414)> | 静息心率采样数据聚合统计请求模型。 |


#### RestingHeartRateAggregateResult


type RestingHeartRateAggregateResult = healthStore.AggregateResult<healthFields.RestingHeartRateAggregation>


静息心率聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.RestingHeartRateAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11821829192414)> | 静息心率聚合结果数据模型。 |


#### Rower


type Rower = healthStore.ExerciseSequence<healthFields.RowerSummary, healthFields.RowerDetail>


划船机锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.RowerSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1604202162518), [healthFields.RowerDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section958022142216)> | 划船机锻炼记录数据模型。 |


#### Rowing


type Rowing = healthStore.ExerciseSequence<healthFields.RowingSummary, healthFields.RowingDetail>


赛艇锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.RowingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section653019515312), [healthFields.RowingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section4348954172819)> | 赛艇锻炼记录数据模型。 |


#### Running


type Running = healthStore.ExerciseSequence<healthFields.RunningSummary, healthFields.RunningDetail>


户外跑步锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011), [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019)> | 户外跑步锻炼记录数据模型。 |


#### ScubaDiving


type ScubaDiving = healthStore.ExerciseSequence<healthFields.ScubaDivingSummary, healthFields.ScubaDivingDetail>


水肺潜水锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.ScubaDivingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section318411033320), [healthFields.ScubaDivingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section989110199238)> | 水肺潜水锻炼记录数据模型。 |


#### Skiing


type Skiing = healthStore.ExerciseSequence<healthFields.SkiingSummary, healthFields.SkiingDetail>


滑雪锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.SkiingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section37524095920), [healthFields.SkiingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1119141665514)> | 滑雪锻炼记录数据模型。 |


#### SkinTemperature


type SkinTemperature = healthStore.SamplePoint<healthFields.SkinTemperature>


皮肤体温采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.SkinTemperature](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1987717196217)> | 皮肤体温采样数据模型。 |


#### SkinTemperatureAggregateRequest


type SkinTemperatureAggregateRequest = healthStore.AggregateRequest<healthFields.SkinTemperatureAggregation>


皮肤体温采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.SkinTemperatureAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section140143554319)> | 皮肤体温采样数据聚合统计请求模型。 |


#### SkinTemperatureAggregateResult


type SkinTemperatureAggregateResult = healthStore.AggregateResult<healthFields.SkinTemperatureAggregation>


皮肤体温聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.SkinTemperatureAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section140143554319)> | 皮肤体温聚合结果数据模型。 |


#### Sled


type Sled = healthStore.ExerciseSequence<healthFields.SledSummary, healthFields.SledDetail>


滑雪橇锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.SledSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1652592714511), [healthFields.SledDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section14520143010413)> | 滑雪橇锻炼记录数据模型。 |


#### SleepNapRecord


type SleepNapRecord = healthStore.HealthSequence<healthFields.SleepNap, healthFields.SleepDetail>


零星小睡健康记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.HealthSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section1038711561532)<[healthFields.SleepNap](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section149051398168), [healthFields.SleepDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16105838111514)> | 零星小睡健康记录数据模型。 |


#### SleepRecord


type SleepRecord = healthStore.HealthSequence<healthFields.Sleep, healthFields.SleepDetail>


夜间睡眠健康记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.HealthSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section1038711561532)<[healthFields.Sleep](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section11560114121214), [healthFields.SleepDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section16105838111514)> | 夜间睡眠健康记录数据模型。 |


#### Snowboarding


type Snowboarding = healthStore.ExerciseSequence<healthFields.SnowboardingSummary, healthFields.SnowboardingDetail>


单板滑雪锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.SnowboardingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section41271158985), [healthFields.SnowboardingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1593115514711)> | 单板滑雪锻炼记录数据模型。 |


#### Spinning


type Spinning = healthStore.ExerciseSequence<healthFields.CyclingSummary, healthFields.CyclingDetail>


动感单车锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.CyclingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section18131342132411), [healthFields.CyclingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1292902313238)> | 动感单车锻炼记录数据模型。 |


#### Sports


type Sports = healthStore.ExerciseSequence<healthFields.SportsSummary, healthFields.SportsDetail>


通用锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.SportsSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section15586141212712), [healthFields.SportsDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section758116127273)> | 通用锻炼记录数据模型。 |


#### Stress


type Stress = healthStore.SamplePoint<healthFields.Stress>


压力采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.Stress](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1199164115227)> | 压力采样数据模型。 |


#### StressAggregateRequest


type StressAggregateRequest = healthStore.AggregateRequest<healthFields.StressAggregation>


压力采样数据聚合统计请求模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateRequest](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section599483722019)<[healthFields.StressAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section58707765616)> | 压力采样数据聚合统计请求模型。 |


#### StressAggregateResult


type StressAggregateResult = healthStore.AggregateResult<healthFields.StressAggregation>


压力聚合结果数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.AggregateResult](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section19656142151412)<[healthFields.StressAggregation](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section58707765616)> | 压力聚合结果数据模型。 |


#### TrailRunning


type TrailRunning = healthStore.ExerciseSequence<healthFields.RunningSummary, healthFields.RunningDetail>


越野跑锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.RunningSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section13878173115011), [healthFields.RunningDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section8876931155019)> | 越野跑锻炼记录数据模型。 |


#### Walking


type Walking = healthStore.ExerciseSequence<healthFields.WalkingSummary, healthFields.WalkingDetail>


户外步行锻炼记录数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.ExerciseSequence](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section17704373316)<[healthFields.WalkingSummary](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1532671232411), [healthFields.WalkingDetail](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section57131952192319)> | 户外步行锻炼数据模型记录。 |


#### Weight


type Weight = healthStore.SamplePoint<healthFields.Weight>


体重采样数据模型。


**系统能力：** SystemCapability.Health.HealthStore


**起始版本：** 5.0.0(12)


| 类型 | **说明** |
| --- | --- |
| [healthStore.SamplePoint](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthstore#section341712418323)<[healthFields.Weight](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/health-api-healthfields#section1534182411503)> | 体重采样数据模型。 |