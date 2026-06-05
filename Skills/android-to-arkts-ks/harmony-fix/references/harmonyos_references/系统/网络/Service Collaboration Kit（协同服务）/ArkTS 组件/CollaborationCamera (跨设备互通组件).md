# CollaborationCamera (跨设备互通组件)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/servicecollaboration-collaborationcamera


该模块提供了组件[createCollaborationCameraMenuItems](#section1633482912443)和[CollaborationCameraStateDialog](#section158671330145417)，两者需要配合使用，完成分布式跨端能力，如在2in1端跨端调用手机端拍照。


通过[createCollaborationCameraMenuItems](#section1633482912443)组件，可以获取组网内具有对应能力的设备列表。用户选择对应的设备后，拉起应用。调用[CollaborationCameraStateDialog](#section158671330145417)，应用将弹出提示框，提示对端应用状态。


废弃说明：**从5.0.0(12)开始废弃，建议使用[CollaborationService](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/servicecollaboration-collaborationservice)替代。


**起始版本：** 4.0.0(10)


#### 导入模块


```typescript
import { CollaborationCameraStateDialog, createCollaborationCameraMenuItems, CollaborationCameraBusinessFilter} from '@kit.ServiceCollaborationKit';
```

