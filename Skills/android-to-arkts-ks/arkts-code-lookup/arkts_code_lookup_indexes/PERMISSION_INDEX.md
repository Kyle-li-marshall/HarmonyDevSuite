# 权限类型速查索引

> 用于代码生成时快速判断权限类型，选择对应的处理流程

---

## 处理流程总览

| 权限类型 | 授权方式 | 所需步骤 |
|---------|---------|---------|
| **A. 普通开放 - 系统授权** | system_grant | 声明权限 → 访问接口 |
| **B. 普通开放 - 用户授权** | user_grant | 声明权限 → 运行时弹窗申请 → 访问接口 |
| **C. 受限 - 系统授权** | system_grant | AGC审批 → 声明权限（ACL方式） → 访问接口 |
| **D. 受限 - 用户授权** | user_grant | AGC审批 → 声明权限（ACL方式） → 运行时弹窗申请 → 访问接口 |
| **E. 受限 - 手动设置授权** | manual_settings | AGC审批 → 声明权限（ACL方式） → openPermissionOnSetting引导 |
| **F. 企业/MDM专用** | system_grant | 仅企业/MDM应用可用，需手动签名，声明权限 |

---

## A 类：普通开放权限 - 系统授权（system_grant）

**处理方式**：仅在 `module.json5` 中声明，系统安装时自动授权，无需运行时弹窗。

> 参考文档：`app-permissions/requesting_permission/声明权限.md`

| 权限名 | 用途 | 起始版本 |
|-------|------|---------|
| `ohos.permission.USE_BLUETOOTH` | 查看蓝牙的配置 | 8 |
| `ohos.permission.GET_BUNDLE_INFO` | 查询应用的基本信息 | 7 |
| `ohos.permission.PREPARE_APP_TERMINATE` | 关闭前执行自定义的预关闭动作 | 10 |
| `ohos.permission.PRINT` | 获取打印框架的能力 | 10 |
| `ohos.permission.DISCOVER_BLUETOOTH` | 配置本地蓝牙，查找远端设备且与之配对连接 | 8 |
| `ohos.permission.ACCELEROMETER` | 读取加速度传感器的数据 | 7 |
| `ohos.permission.ACCESS_BIOMETRIC` | 使用生物特征识别能力进行身份认证 | 6 |
| `ohos.permission.ACCESS_NOTIFICATION_POLICY` | 在本设备上允许应用访问通知策略 | 7 |
| `ohos.permission.GET_NETWORK_INFO` | 获取数据网络信息 | 8 |
| `ohos.permission.SET_NETWORK_INFO` | 配置数据网络 | 8 |
| `ohos.permission.GET_WIFI_INFO` | 获取Wi-Fi信息和使用P2P能力 | 8 |
| `ohos.permission.GYROSCOPE` | 读取陀螺仪传感器的数据 | 7 |
| `ohos.permission.INTERNET` | 使用Internet网络 | 9 |
| `ohos.permission.KEEP_BACKGROUND_RUNNING` | Service Ability在后台持续运行 | 8 |
| `ohos.permission.NFC_CARD_EMULATION` | 实现卡模拟功能 | 8 |
| `ohos.permission.NFC_TAG` | 读写Tag卡片 | 7 |
| `ohos.permission.PRIVACY_WINDOW` | 将窗口设置为隐私窗口，禁止截屏录屏 | 9 |
| `ohos.permission.PUBLISH_AGENT_REMINDER` | 该应用使用后台代理提醒 | 7 |
| `ohos.permission.SET_WIFI_INFO` | 配置Wi-Fi设备 | 8 |
| `ohos.permission.VIBRATE` | 控制马达振动 | 7 |
| `ohos.permission.CLEAN_BACKGROUND_PROCESSES` | 根据其包名来识别并清理相关的后台进程 | 7 |
| `ohos.permission.COMMONEVENT_STICKY` | 发布粘性公共事件 | 7 |
| `ohos.permission.ACCESS_CERT_MANAGER` | 进行查询证书及私有凭据等操作 | 9 |
| `ohos.permission.RUN_DYN_CODE` | 系统方舟运行时引擎在受限模式下执行动态下发的方舟字节码 | 11 |
| `ohos.permission.READ_CLOUD_SYNC_CONFIG` | 接入云空间的应用查询应用云同步相关配置信息 | 11 |
| `ohos.permission.STORE_PERSISTENT_DATA` | 存储持久化的数据，该数据直到设备恢复出厂设置或重装系统才会被清除 | 11 |
| `ohos.permission.ACCESS_EXTENSIONAL_DEVICE_DRIVER` | 使用外接设备增强功能 | 11 |
| `ohos.permission.READ_ACCOUNT_LOGIN_STATE` | 读取用户账号的登录状态 | 12 |
| `ohos.permission.ACCESS_SERVICE_NAVIGATION_INFO` | 访问导航信息服务 | 12 |
| `ohos.permission.PROTECT_SCREEN_LOCK_DATA` | 在锁屏后保护本应用敏感数据不被访问 | 12 |
| `ohos.permission.ACCESS_CAR_DISTRIBUTED_ENGINE` | 访问出行分布式业务引擎 | 12 |
| `ohos.permission.WINDOW_TOPMOST` | 将窗口设置为应用置顶窗口 | 13 |
| `ohos.permission.MANAGE_INPUT_INFRARED_EMITTER` | 使用红外接口 | 12 |
| `ohos.permission.INPUT_KEYBOARD_CONTROLLER` | 设置键盘功能键状态 | 15 |
| `ohos.permission.SET_ABILITY_INSTANCE_INFO` | 单独配置每个Ability的图标和标签信息 | 15 |
| `ohos.permission.NDK_START_SELF_UI_ABILITY` | 通过C API启动同应用的UIAbility | 15 |
| `ohos.permission.GET_FILE_ICON` | 获取指定类型文件的文件图标 | 17 |
| `ohos.permission.DETECT_GESTURE` | 感知手势操作 | 20 |
| `ohos.permission.kernel.NET_RAW` | 抓取网络数据包 | 20 |
| `ohos.permission.kernel.DEBUGGER` | 获取调试能力 | 20 |
| `ohos.permission.kernel.ALLOW_DEBUG` | C/C++程序被调试 | 20 |
| `ohos.permission.BACKGROUND_MANAGER_POWER_SAVE_MODE` | 设置自身进程的省电模式 | 20 |
| `ohos.permission.SET_WINDOW_TRANSPARENT` | 设置主窗容器透明和去除主窗外边框阴影 | 20 |
| `ohos.permission.START_WINDOW_BELOW_LOCK_SCREEN` | 在锁屏状态下被启动 | 21 |
| `ohos.permission.kernel.IGNORE_LIBRARY_VALIDATION` | 独立二进制程序加载具有不同ownerid的独立二进制SO | 20 |
| `ohos.permission.TIMEOUT_SCREENOFF_DISABLE_LOCK` | 使能超时息屏不锁屏功能 | 22 |
| `ohos.permission.LOCK_WINDOW_CURSOR` | 在窗口获焦时锁定鼠标光标 | 22 |

---

## B 类：普通开放权限 - 用户授权（user_grant）

**处理方式**：声明权限 + 调用 `requestPermissionsFromUser()` 运行时弹窗。
若用户首次拒绝后，调用 `requestPermissionOnSetting()` 引导到设置（需 API ≥ 12）。

> 参考文档：`app-permissions/requesting_permission/声明权限.md` + `向用户申请授权.md` + `再次向用户申请授权.md`

| 权限名 | 用途 | 起始版本 | 特殊说明 |
|-------|------|---------|---------|
| `ohos.permission.ACCESS_BLUETOOTH` | 接入蓝牙并使用蓝牙功能 | 10 | — |
| `ohos.permission.MEDIA_LOCATION` | 访问用户媒体文件中的地理位置信息 | 7 | — |
| `ohos.permission.APP_TRACKING_CONSENT` | 读取开放匿名设备标识符 | 9 | 弹窗取决于系统"跨应用关联"开关 |
| `ohos.permission.ACTIVITY_MOTION` | 读取用户的运动状态 | 7 | — |
| `ohos.permission.CAMERA` | 使用相机 | 9 | — |
| `ohos.permission.DISTRIBUTED_DATASYNC` | 不同设备间的数据交换 | 7 | — |
| `ohos.permission.LOCATION_IN_BACKGROUND` | 在后台运行时获取设备位置信息 | 7 | **特殊流程**（见下文） |
| `ohos.permission.LOCATION` | 获取设备位置信息 | 7 | 必须同时申请 APPROXIMATELY_LOCATION；支持单次授权 |
| `ohos.permission.APPROXIMATELY_LOCATION` | 获取设备模糊位置信息 | 9 | 支持单次授权 |
| `ohos.permission.MICROPHONE` | 使用麦克风 | 8 | — |
| `ohos.permission.READ_CALENDAR` | 读取日历信息 | 8 | — |
| `ohos.permission.WRITE_CALENDAR` | 添加、移除或更改日历活动 | 8 | — |
| `ohos.permission.READ_HEALTH_DATA` | 读取用户的健康数据 | 7 | — |
| `ohos.permission.ACCESS_NEARLINK` | 接入星闪并使用星闪能力，例如配对、连接外围设备等 | 12 | — |
| `ohos.permission.READ_WRITE_DOWNLOAD_DIRECTORY` | 访问公共目录下Download目录及子目录 | 11 | PC/2in1 \| Tablet |
| `ohos.permission.READ_WRITE_DOCUMENTS_DIRECTORY` | 访问公共目录下的Documents目录及子目录 | 11 | PC/2in1 \| Tablet |
| `ohos.permission.CUSTOM_SCREEN_CAPTURE` | 获取屏幕图像 | 14 | PC/2in1 \| Tablet \| Phone |
| `ohos.permission.READ_MEDIA` | 读取用户外部存储中的媒体文件信息 | 7 | — |
| `ohos.permission.WRITE_MEDIA` | 读写用户外部存储中的媒体文件信息 | 7 | — |

> **注意**：`READ_WRITE_DOWNLOAD_DIRECTORY`（v11）和 `READ_WRITE_DOCUMENTS_DIRECTORY`（v11）虽已变更为 normal 级别，但当前版本仍需采用**受限权限申请方式**（ACL），处理参考 D 类流程。

---

## C 类：受限开放权限 - 系统授权（restricted + system_grant）

**处理方式**：
1. 向 AGC（AppGallery Connect）提交申请并获取 Profile，将受限权限添加到 ACL
2. 在 `module.json5` 中声明权限（使用 ACL 方式）
3. 无需运行时弹窗，系统自动授权

> 参考文档：`app-permissions/requesting_permission/申请受限权限.md`

| 权限名 | 用途 | 级别 | 起始版本 |
|-------|------|------|---------|
| `ohos.permission.SYSTEM_FLOAT_WINDOW` | 使用悬浮窗的能力 | system_basic | 7 |
| `ohos.permission.ACCESS_DDK_USB` | 扩展外设驱动访问USB DDK接口开发USB总线扩展外设驱动 | system_basic | 11 |
| `ohos.permission.ACCESS_DDK_HID` | 扩展外设驱动访问HID DDK接口开发HID类扩展外设驱动 | system_basic | 11 |
| `ohos.permission.FILE_ACCESS_PERSIST` | 支持持久化访问文件Uri | normal | 11 |
| `ohos.permission.INTERCEPT_INPUT_EVENT` | 拦截输入事件 | system_basic | 11 |
| `ohos.permission.INPUT_MONITORING` | 监听输入事件 | system_basic | 7 |
| `ohos.permission.READ_WRITE_USER_FILE` | 访问并修改用户目录下的文件 | system_basic | 13 |
| `ohos.permission.READ_WRITE_USB_DEV` | 连接设备，并通过USB调试读写该设备 | system_basic | 13 |
| `ohos.permission.GET_WIFI_PEERS_MAC` | 获取对端Wi-Fi设备的MAC地址 | system_basic | 8 |
| `ohos.permission.SET_TELEPHONY_ESIM_STATE_OPEN` | 运营商应用添加eSIM配置文件 | system_basic | 13 |
| `ohos.permission.kernel.DISABLE_CODE_MEMORY_PROTECTION` | 禁用本应用的代码运行时完整性保护 | system_basic | 14 |
| `ohos.permission.kernel.ALLOW_WRITABLE_CODE_MEMORY` | 申请可写可执行匿名内存 | system_basic | 14 |
| `ohos.permission.kernel.ALLOW_EXECUTABLE_FORT_MEMORY` | 系统JS引擎申请带MAP_FORT标识的匿名可执行内存 | system_basic | 14 |
| `ohos.permission.MANAGE_PASTEBOARD_APP_SHARE_OPTION` | 设置或移除剪贴板数据的可粘贴范围 | system_basic | 14 |
| `ohos.permission.MANAGE_UDMF_APP_SHARE_OPTION` | 设置或移除其使用UDMF支持的数据分享范围 | system_basic | 14 |
| `ohos.permission.ACCESS_DISK_PHY_INFO` | 获取硬盘的硬件信息 | system_basic | 15 |
| `ohos.permission.PRELOAD_FILE` | 预加载文件以提升文件打开速度 | system_basic | 15 |
| `ohos.permission.SET_PAC_URL` | 设置代理自动配置脚本地址 | system_basic | 15 |
| `ohos.permission.PERSONAL_MANAGE_RESTRICTIONS` | 设备管理应用管理个人设备限制策略 | system_basic | 15 |
| `ohos.permission.START_PROVISIONING_MESSAGE` | 启动设备管理业务部署流程，将该应用激活为个人设备管理应用 | system_basic | 15 |
| `ohos.permission.USE_FRAUD_CALL_LOG_PICKER` | 使用诈骗通话记录选择器，获取通话记录内容 | system_basic | 15 |
| `ohos.permission.USE_FRAUD_MESSAGES_PICKER` | 使用诈骗短信选择器，获取短信内容 | system_basic | 15 |
| `ohos.permission.PERSISTENT_BLUETOOTH_PEERS_MAC` | 固化对端蓝牙设备MAC对应的虚拟地址 | system_basic | 16 |
| `ohos.permission.ACCESS_VIRTUAL_SCREEN` | 管控虚拟屏 | system_basic | 16 |
| `ohos.permission.MANAGE_APN_SETTING` | 读取或设置APN信息 | system_basic | 16 |
| `ohos.permission.GET_WIFI_LOCAL_MAC` | 获取本机的Wi-Fi设备的MAC地址 | system_basic | 8 |
| `ohos.permission.kernel.ALLOW_USE_JITFORT_INTERFACE` | 调用JITFort接口更新MAP_FORT内存的内容 | system_basic | 16 |
| `ohos.permission.GET_ETHERNET_LOCAL_MAC` | 查询以太网当前MAC地址 | system_basic | 13 |
| `ohos.permission.kernel.DISABLE_GOTPLT_RO_PROTECTION` | 关闭进程内.got.plt段的只读保护 | system_basic | 17 |
| `ohos.permission.USE_FRAUD_APP_PICKER` | 使用诈骗应用选择器，获取应用信息 | system_basic | 18 |
| `ohos.permission.ACCESS_DDK_DRIVERS` | 扩展外设驱动客户端绑定到扩展外设驱动服务端 | system_basic | 18 |
| `ohos.permission.ACCESS_DDK_SCSI_PERIPHERAL` | 扩展外设驱动访问SCSI DDK接口开发SCSI Peripheral扩展外设驱动 | system_basic | 18 |
| `ohos.permission.kernel.SUPPORT_PLUGIN` | 主体应用安装插件 | system_basic | 19 |
| `ohos.permission.CUSTOM_SANDBOX` | 将沙箱类型改为动态沙箱 | system_basic | 18 |
| `ohos.permission.MANAGE_SCREEN_TIME_GUARD` | 调用屏幕时间守护相关接口，进行屏幕使用限制、应用访问控制、管控使用时间等操作 | system_basic | 20 |
| `ohos.permission.CUSTOMIZE_SAVE_BUTTON` | 自定义保存控件的图标和文本 | system_basic | 20 |
| `ohos.permission.GET_ABILITY_INFO` | 根据URI或者FileType查询Ability信息 | system_basic | 20 |
| `ohos.permission.ACCESS_FIDO2_ONLINEAUTH` | 使用通行密钥服务的NDK | system_basic | 20 |
| `ohos.permission.USE_FLOAT_BALL` | 使用全局闪控球的能力 | system_basic | 20 |
| `ohos.permission.DLP_GET_HIDE_STATUS` | 使用信息隐藏接口，获取信息隐藏状态的能力 | system_basic | 18 |
| `ohos.permission.READ_LOCAL_DEVICE_NAME` | 获取本机的设备显示名 | system_basic | 20 |
| `ohos.permission.KEEP_BACKGROUND_RUNNING_SYSTEM` | 申请特殊类型长时任务，如在手机上申请计算任务类型的长时任务 | system_basic | 20 |
| `ohos.permission.LINKTURBO` | 使用多网并发等网络加速能力 | system_basic | 20 |
| `ohos.permission.ACCESS_NET_TRACE_INFO` | 使用网络探测和获取TraceRoute信息的维测能力，用于检测网络时延较大的可能故障原因 | system_basic | 20 |
| `ohos.permission.SET_SYSTEMSHARE_APPLAUNCHTRUSTLIST` | 配置系统分享的目标应用名单 | system_basic | 21 |
| `ohos.permission.WEB_NATIVE_MESSAGING` | 使用Web本地通信能力 | system_basic | 21 |
| `ohos.permission.SUBSCRIBE_NOTIFICATION` | 读取系统或者已安装应用发布的通知 | system_basic | 22 |
| `ohos.permission.GET_IP_MAC_INFO` | 获取网络设备的IP和MAC地址 | system_basic | 22 |
| `ohos.permission.kernel.LOAD_INDEPENDENT_LIBRARY` | 加载二进制证书签名的共享库 | system_basic | 20 |
| `ohos.permission.CRYPTO_EXTENSION_REGISTER` | 注册和注销crypto扩展 | system_basic | 22 |

---

## D 类：受限开放权限 - 用户授权（restricted + user_grant）

**处理方式**：
1. 向 AGC 提交申请并获取 Profile，将受限权限添加到 ACL
2. 在 `module.json5` 中声明权限（ACL 方式，需填写 `reason` 和 `usedScene`）
3. 运行时调用 `requestPermissionsFromUser()` 弹窗申请
4. 若被拒绝，调用 `requestPermissionOnSetting()` 引导到设置（需 API ≥ 12）

> 参考文档：`app-permissions/requesting_permission/申请受限权限.md` + `向用户申请授权.md`

| 权限名 | 用途 | 特殊场景限制 | 起始版本 |
|-------|------|------------|---------|
| `ohos.permission.READ_CONTACTS` | 读取联系人数据 | 仅克隆/备份/同步场景 | 8 |
| `ohos.permission.WRITE_CONTACTS` | 添加、移除或更改联系人数据 | 仅克隆/备份/同步场景 | 8 |
| `ohos.permission.READ_AUDIO` | 读取用户公共目录的音频文件 | 仅克隆/备份/同步场景 | 9 |
| `ohos.permission.WRITE_AUDIO` | 修改用户公共目录的音频文件 | 仅克隆/备份/同步场景 | 9 |
| `ohos.permission.READ_IMAGEVIDEO` | 读取用户公共目录的图片或视频文件 | 仅克隆/备份/同步场景 | 9 |
| `ohos.permission.WRITE_IMAGEVIDEO` | 修改用户公共目录的图片或视频文件 | 仅克隆/备份/同步场景 | 9 |
| `ohos.permission.READ_WRITE_DESKTOP_DIRECTORY` | 访问公共目录下Desktop目录及子目录 | 仅PC/2in1设备 | 11 |
| `ohos.permission.READ_PASTEBOARD` | 读取剪贴板 | 银行/口令/文档编辑/输入法/开源框架 | 11 |
| `ohos.permission.SHORT_TERM_WRITE_IMAGEVIDEO` | 保存图片、视频到用户公共目录 | 无法使用安全保存控件 | 12 |
| `ohos.permission.READ_WHOLE_CALENDAR` | 读取所有的日历信息 | — | 9 |
| `ohos.permission.WRITE_WHOLE_CALENDAR` | 添加、移除或更改所有的日历活动 | — | 9 |

---

## E 类：受限开放权限 - 手动设置授权（restricted + manual_settings）

**处理方式**：
1. 向 AGC 提交申请并获取 Profile，将受限权限添加到 ACL
2. 在 `module.json5` 中声明权限（ACL 方式）
3. 运行时检查权限状态，若未授权则调用 `openPermissionOnSetting()` 引导到系统设置手动开启

> 参考文档：`app-permissions/requesting_permission/手动设置授权.md` + `申请受限权限.md`

| 权限名 | 用途 | 支持设备 | 特殊场景 | 起始版本 |
|-------|------|---------|---------|---------|
| `ohos.permission.HOOK_KEY_EVENT` | 拦截键盘输入事件 | PC/2in1 \| Tablet | 证券登录或交易：应用内进行证券登录或交易，如股票、期货、债券交易等 | 21 |
| `ohos.permission.CUSTOM_SCREEN_RECORDING` | 无需弹窗录制屏幕 | PC/2in1 | 具有录屏功能，界面上有触发录屏的UI组件，触发后可录制系统画面 | 22 |
| `ohos.permission.ACCESS_USER_FULL_DISK` | 无需弹窗访问用户公共路径 | PC/2in1 | 远程登录客户端类应用：可在本地设备上显示远程设备的画面 | 22 |

---

## F 类：企业/MDM 专用权限

**处理方式**：
- 这些权限**仅限企业定制设备**，不上架华为应用市场
- **不支持自动签名**，需手动签名（在 AGC 获取企业 Profile）
- 在 `module.json5` 中声明权限（ACL 方式）
- 授权方式均为 `system_grant`，无需运行时弹窗

> 参考文档：`app-permissions/permissions_list/企业类应用可用权限.md` + `仅MDM应用可用权限.md`

**企业普通应用（enterprise_normal）可用权限：**

| 权限名 | 用途 | 起始版本 |
|-------|------|---------|
| `ohos.permission.SET_FILE_GUARD_POLICY` | 下发文件管控策略 | 10 |
| `ohos.permission.FILE_GUARD_MANAGER` | 进行公共目录扫描及设置文件扩展属性 | 10 |
| `ohos.permission.FILE_GUARD_FILE_WRITE` | 企业应用修改文件 | 20 |
| `ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS` | 跨系统本地账号交互 | 7 |
| `ohos.permission.GET_RUNNING_INFO` | 获取运行态信息 | 7 |
| `ohos.permission.RUNNING_STATE_OBSERVER` | 监听应用状态 | 7 |
| `ohos.permission.GET_BUNDLE_INFO_PRIVILEGED` | 查询应用的基本信息和其他敏感信息 | 7 |
| `ohos.permission.GET_WIFI_CONFIG` | 获取Wi-Fi的配置信息 | 8 |
| `ohos.permission.SET_WIFI_CONFIG` | 配置Wi-Fi信息 | 8 |
| `ohos.permission.GET_DOMAIN_ACCOUNTS` | 查询域账号信息 | 10 |
| `ohos.permission.QUERY_AUDIT_EVENT` | 企业安全类应用查询安全审计事件 | 12 |
| `ohos.permission.KILL_APP_PROCESSES` | 系统应用结束其他应用进程 | 12 |
| `ohos.permission.MANAGE_ENTERPRISE_WIFI_CONNECTION` | 管理Wi-Fi的连接 | 15 |
| `ohos.permission.ACCESS_ENTERPRISE_USER_TRUSTED_CERT` | 管理企业设备的用户CA证书 | 18 |
| `ohos.permission.MANAGE_NET_FIREWALL` | 系统应用配置防火墙规则 | 12 |
| `ohos.permission.GET_NET_FIREWALL` | 系统应用查询防火墙规则和查询防火墙拦截记录 | 12 |
| `ohos.permission.GET_DOMAIN_ACCOUNT_SERVER_CONFIGS` | 获取域账号服务器配置 | 18 |
| `ohos.permission.MANAGE_DOMAIN_ACCOUNT_SERVER_CONFIGS` | 管理域账号服务器配置 | 18 |
| `ohos.permission.MANAGE_DOMAIN_ACCOUNTS` | 管理域账号 | 18 |
| `ohos.permission.GET_SIGNATURE_INFO` | 获取应用包的签名信息 | 18 |
| `ohos.permission.VISIBLE_WINDOW_INFO` | 获取当前屏幕的可见窗口信息 | 18 |
| `ohos.permission.kernel.AUTH_AUDIT_EVENT` | 企业安全应用阻断安全审计事件 | 20 |
| `ohos.permission.SUPPORT_APP_SERVICE_EXTENSION` | 作为AppServiceExtension被拉起 | 20 |
| `ohos.permission.ENTERPRISE_MANAGE_EAP` | 企业网络安全软件在EAP报文中新增私有信息 | 20 |
| `ohos.permission.SUPPORT_INSTALL_ON_U1` | 企业普通应用安装在特定用户下 | 20 |
| `ohos.permission.QUERY_LOCAL_WORKSPACES` | 企业普通应用查询工作空间和不允许删除的空间列表 | 20 |
| `ohos.permission.SET_NET_EXT_ATTRIBUTE` | 设置网络扩展属性 | 20 |
| `ohos.permission.MANAGE_ANTIVIRUS` | 企业应用管理防病毒软件 | 20 |
| `ohos.permission.REGISTER_ANTIVIRUS` | 企业防病毒软件向系统注册、更新基本信息 | 20 |
| `ohos.permission.CALL_TPM_CMD` | 调用TPM（Trusted Platform Module）命令 | 20 |
| `ohos.permission.ENTERPRISE_WORKSPACES_EVENT_SUBSCRIBE` | 企业应用订阅企业数字空间相关事件 | 20 |
| `ohos.permission.sec.ACCESS_UDID` | 获取UDID | 7 |

**仅MDM应用（enterprise_mdm）可用权限：**

| 权限名 | 用途 | 起始版本 |
|-------|------|---------|
| `ohos.permission.ENTERPRISE_GET_DEVICE_INFO` | 激活设备管理应用 | 10 |
| `ohos.permission.ENTERPRISE_GET_NETWORK_INFO` | 设备管理应用查询网络信息 | 10 |
| `ohos.permission.ENTERPRISE_INSTALL_BUNDLE` | 设备管理应用安装和卸载包 | 10 |
| `ohos.permission.ENTERPRISE_MANAGE_SET_APP_RUNNING_POLICY` | 设备管理应用设置应用运行管理策略 | 10 |
| `ohos.permission.ENTERPRISE_RESET_DEVICE` | 设备管理应用恢复设备出厂设置 | 10 |
| `ohos.permission.ENTERPRISE_SET_ACCOUNT_POLICY` | 设备管理应用设置账户管理策略 | 10 |
| `ohos.permission.ENTERPRISE_SET_BUNDLE_INSTALL_POLICY` | 设备管理应用设置包安装管理策略 | 10 |
| `ohos.permission.ENTERPRISE_SET_DATETIME` | 设备管理应用设置系统时间 | 9 |
| `ohos.permission.ENTERPRISE_SET_NETWORK` | 设备管理应用设置网络信息 | 10 |
| `ohos.permission.ENTERPRISE_SET_WIFI` | 设备管理应用设置和查询WiFi信息 | 10 |
| `ohos.permission.ENTERPRISE_SUBSCRIBE_MANAGED_EVENT` | 设备管理应用订阅管理事件 | 9 |
| `ohos.permission.ENTERPRISE_RESTRICT_POLICY` | 设备管理员下发和获取限制类策略 | 10 |
| `ohos.permission.ENTERPRISE_SET_SCREENOFF_TIME` | 设备管理员设置系统休眠时间 | 10 |
| `ohos.permission.ENTERPRISE_MANAGE_USB` | 设备管理员管理USB | 10 |
| `ohos.permission.ENTERPRISE_MANAGE_NETWORK` | 设备管理员管理网络 | 10 |
| `ohos.permission.ENTERPRISE_MANAGE_CERTIFICATE` | 设备管理员管理证书 | 10 |
| `ohos.permission.ENTERPRISE_GET_SETTINGS` | 设备管理员查询“设置”应用数据 | 10 |
| `ohos.permission.ENTERPRISE_SET_BROWSER_POLICY` | 设备设置/取消浏览器策略 | 10 |
| `ohos.permission.SET_ENTERPRISE_INFO` | 设备管理应用设置企业信息 | 9 |
| `ohos.permission.ENTERPRISE_MANAGE_SECURITY` | 设备设置安全管理策略 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_BLUETOOTH` | 设备管理应用设置和查询蓝牙信息 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_SYSTEM` | 设备管理系统设置参数策略 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_WIFI` | 设备管理应用设置和查询WIFI信息 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_RESTRICTIONS` | 设备管理应用管理限制策略 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_APPLICATION` | 设备管理应用管理应用策略 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_LOCATION` | 设备管理应用设置和查询位置信息 | 11 |
| `ohos.permission.ENTERPRISE_REBOOT` | 设备管理应用进行关机重启操作 | 11 |
| `ohos.permission.ENTERPRISE_LOCK_DEVICE` | 设备管理应用锁定设备 | 11 |
| `ohos.permission.ENTERPRISE_MANAGE_SETTINGS` | 设备管理应用管理设置 | 11 |
| `ohos.permission.ENTERPRISE_OPERATE_DEVICE` | 设备管理应用操作设备 | 12 |
| `ohos.permission.ENTERPRISE_ADMIN_MANAGE` | 管理设备管理应用 | 12 |
| `ohos.permission.ENTERPRISE_RECOVERY_KEY` | 管理企业级恢复密钥 | 13 |
| `ohos.permission.ENTERPRISE_MANAGE_DELEGATED_POLICY` | 设备管理应用委托其他应用设置设备管控策略 | 14 |
| `ohos.permission.ENTERPRISE_GET_ALL_BUNDLE_INFO` | 设备管理应用获取设备所有应用信息 | 20 |
| `ohos.permission.ENTERPRISE_SET_USER_RESTRICTION` | 设备管理应用限制用户修改系统设置 | 20 |
| `ohos.permission.ENTERPRISE_MANAGE_APN` | 设备管理应用管理设备APN策略 | 20 |
| `ohos.permission.ENTERPRISE_MANAGE_TELEPHONY` | 设备管理应用管理设备通话策略 | 20 |
| `ohos.permission.ENTERPRISE_SET_KIOSK` | 设备管理应用设置Kiosk模式 | 20 |
| `ohos.permission.ENTERPRISE_MANAGE_LOCAL_PUBLICSPACES` | 企业应用启用、创建、删除工作空间 | 20 |
| `ohos.permission.ENTERPRISE_FILE_TRANSFER_AUDIT_POLICY_MANAGEMENT` | MDM应用管理文件传输的策略和审计信息 | 20 |
| `ohos.permission.ENTERPRISE_SET_WALLPAPER` | 设备管理应用设置壁纸 | 20 |
| `ohos.permission.MANAGE_PREINSTALLED_ANTIVIRUS` | MDM应用管理系统预装的防病毒软件 | 20 |
| `ohos.permission.ENTERPRISE_MANAGE_USER_GRANT_PERMISSION` | 设备管理应用（MDM）设置user_grant类权限策略 | 20 |
| `ohos.permission.ENTERPRISE_DATA_IDENTIFY_FILE` | MDM应用识别文件敏感内容 | 21 |
| `ohos.permission.ENTERPRISE_ACCESS_DLP_FILE` | 设备管理应用（MDM）生成、解密DLP文件，查询DLP文件策略 | 20 |

---

## 特殊处理说明

### 后台位置权限（LOCATION_IN_BACKGROUND）- 特殊流程

申请 `ohos.permission.LOCATION_IN_BACKGROUND` 需要特殊的**分步申请流程**：

1. 先申请前台位置权限（二选一）：
   - 仅模糊位置：`APPROXIMATELY_LOCATION`
   - 精确位置：`APPROXIMATELY_LOCATION` + `LOCATION`
2. 调用 `requestPermissionsFromUser()` 申请前台位置权限，用户点击允许
3. 再调用 `requestPermissionOnSetting()` 拉起权限设置弹窗，引导用户授权后台位置
4. 用户在弹窗中授予后台位置权限

> **备选方案**：可通过申请 LOCATION 类型长时任务 + 前台位置权限替代后台位置权限，无需申请 `LOCATION_IN_BACKGROUND`。

---

### 支持单次授权的权限

以下权限弹窗中包含"**允许本次使用**"选项（基于最小化授权原则）：

| 权限名 | 说明 |
|-------|------|
| `ohos.permission.READ_PASTEBOARD` | 读取剪贴板（受限，D类） |
| `ohos.permission.APPROXIMATELY_LOCATION` | 模糊位置 |
| `ohos.permission.LOCATION` | 精确位置 |
| `ohos.permission.LOCATION_IN_BACKGROUND` | 后台位置 |

**单次授权规则**：
- 应用在前台时保持有效
- 切至后台后 10 秒开始计时，到时取消授权
- 卡片可见或设置了定位类长时任务时，计时暂停
