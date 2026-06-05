# @ohos.wallpaper (壁纸)

> 来源: https://developer.huawei.com/consumer/cn/doc/harmonyos-references/js-apis-wallpaper


壁纸管理服务为HarmonyOS系统服务，提供壁纸切换功能。从API 9开始壁纸管理的接口调整为系统API，壁纸的切换只能通过系统应用来完成。壁纸管理提供壁纸切换通道，使用壁纸的应用（如：桌面）需订阅壁纸变化通知并刷新壁纸显示。

本模块首批接口从API version 7开始支持。后续版本的新增接口，采用上角标单独标记接口的起始版本。


#### 导入模块


```typescript
import { wallpaper } from '@kit.BasicServicesKit';
```


#### WallpaperType7+


定义壁纸的枚举类型。


**系统能力**: SystemCapability.MiscServices.Wallpaper


| 名称 | 值 | 说明 |
| --- | --- | --- |
| WALLPAPER_SYSTEM | 0 | 主屏幕壁纸标识。 |
| WALLPAPER_LOCKSCREEN | 1 | 锁屏壁纸标识。 |

