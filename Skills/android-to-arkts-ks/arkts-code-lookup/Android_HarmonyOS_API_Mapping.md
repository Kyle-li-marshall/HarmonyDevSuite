# Android → HarmonyOS 能力映射速查表

**迁移复杂度说明：**
- 🟢 低 — API 基本对等，改名/小幅适配即可
- 🟡 中 — 概念相似，需一定适配工作
- 🔴 高 — 机制差异大，需重新评估设计

---

## 一、UI 组件

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `TextView` | ArkUI `Text` 组件 | 文本展示 | 🟢 |
| `EditText` | ArkUI `TextInput` / `TextArea` 组件 | 单行/多行文本输入 | 🟢 |
| `ImageView` | ArkUI `Image` 组件 | 图片展示 | 🟢 |
| `Button` | ArkUI `Button` 组件 | 按钮 | 🟢 |
| `ProgressBar` | ArkUI `Progress` 组件 | 进度条 | 🟢 |
| `SeekBar` | ArkUI `Slider` 组件 | 滑动选择器 | 🟢 |
| `CheckBox` / `Switch` | ArkUI `Checkbox` / `Toggle` 组件 | 勾选/开关 | 🟢 |
| `RadioButton` / `RadioGroup` | ArkUI `Radio` 组件 | 单选 | 🟢 |
| `RecyclerView` / `ListView` | ArkUI `List` 组件 | 声明式列表，无需 Adapter/ViewHolder | 🟢 |
| `GridView` / `RecyclerView (Grid)` | ArkUI `Grid` / `WaterFlow` 组件 | 网格/瀑布流布局 | 🟢 |
| `ViewPager` / `ViewPager2` | ArkUI `Swiper` 组件 | 滑动翻页 | 🟢 |
| `ScrollView` / `NestedScrollView` | ArkUI `Scroll` 组件 | 滚动容器 | 🟢 |
| `TabLayout` / `BottomNavigationView` | ArkUI `Tabs` / `TabContent` 组件 | 标签页/底部导航 | 🟢 |
| `ConstraintLayout` | ArkUI `RelativeContainer` 组件 | 相对布局，支持锚点约束 | 🟡 |
| `LinearLayout` | ArkUI `Column` / `Row` 组件 | 垂直/水平线性布局 | 🟢 |
| `FrameLayout` | ArkUI `Stack` 组件 | 层叠布局 | 🟢 |
| `Dialog` / `AlertDialog` | ArkUI `AlertDialog` / `CustomDialog` | 弹窗 | 🟢 |
| `BottomSheetDialog` | ArkUI `BindSheet` / `BindContentCover` | 底部面板/全屏面板 | 🟡 |
| `Spinner` | ArkUI `Select` 组件 | 下拉选择器 | 🟢 |
| `PopupMenu` | ArkUI `Menu` / `BindMenu` / `ContextMenu` | 弹出菜单 | 🟢 |
| `Toast` | `promptAction.showToast` | 轻提示 | 🟢 |
| `Snackbar` | `promptAction.showToast` / `promptAction.showDialog` | 无完全对等组件，用 Toast 或自定义 | 🟡 |
| `SwipeRefreshLayout` | ArkUI `Refresh` 组件 | 下拉刷新容器，高频使用 | 🟢 |
| `Toolbar` / `ActionBar` | ArkUI `Navigation`（内置标题栏区域） / UIDesignKit `HdsNavigation` | Navigation 组件自带标题栏，HdsNavigation 提供动态模糊效果（`@kit.UIDesignKit`） | 🟡 |
| `CardView` / `MaterialCardView` | ArkUI 自定义 `Column`（borderRadius + shadow 属性） / UIDesignKit `HdsListItemCard`（列表场景） | 无原生 Card 组件，列表场景可用 HdsListItemCard，通用场景需自定义 | 🟡 |
| `DatePickerDialog` / `TimePickerDialog` | ArkUI `DatePicker` / `TimePicker` 组件 | 日期/时间滚轮选择器，内置组件无需 import | 🟢 |
| `SearchView` / `SearchBar` | ArkUI `Search` 组件 | 搜索框，内置组件无需 import | 🟢 |

---

## 二、布局与导航

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `Fragment` | ArkUI 自定义组件 + `Navigation` / `NavDestination` | Fragment 兼具 UI 容器和导航两层职责，HarmonyOS 分别由组件和路由承担 | 🟡 |
| `Activity.startActivity` / `Intent` | Ability Kit `startAbility` / `Want` | 页面/Ability 跳转 | 🟡 |
| `DrawerLayout` / `NavigationView` | ArkUI `SideBarContainer` | 侧边抽屉导航，内置组件无需 import | 🟡 |
| `Navigation Component` (Jetpack) | ArkUI `Navigation` + `NavPathStack` | 声明式路由栈管理 | 🟡 |
| `Deep Link` / `App Link` | Ability Kit `Want` + `uri` 字段 + `module.json5` skills 配置 | URI 路由跳转 | 🟡 |
| `Intent.ACTION_SEND`（系统分享） | `systemShare` / `wantConstant` + `UIExtensionAbility` | 调起系统分享面板 | 🟡 |

---

## 三、网络通信

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `OkHttp` / `Retrofit` / `HttpURLConnection` | Network Kit `http` (`@ohos.net.http`) | HTTP 网络请求 | 🟢 |
| `Socket`（TCP/UDP） | Network Kit `socket` (`@ohos.net.socket`) | TCP/UDP 套接字通信 | 🟡 |
| `WebSocket` | Network Kit `webSocket` (`@ohos.net.webSocket`) | WebSocket 长连接通信 | 🟢 |
| `DownloadManager` | Basic Services Kit `request` (`@ohos.request`) | 文件下载任务管理 | 🟡 |
| `WifiManager` | Connectivity Kit `wifiManager` (`@ohos.wifiManager`) | Wi-Fi 管理 | 🟡 |
| `ConnectivityManager` | Network Kit `connection` (`@ohos.net.connection`) | 网络状态监听与切换感知，高频使用 | 🟢 |

---

## 四、数据存储

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `SharedPreferences` / `DataStore` | ArkData `preferences` (`@ohos.data.preferences`) | KV 本地存储 | 🟢 |
| `SQLiteDatabase` / `Room` | ArkData `relationalStore` (`@ohos.data.relationalStore`) | 关系型数据库，支持 SQL | 🟡 |
| `ContentProvider` | ArkData `DataShareExtensionAbility` | 跨应用数据共享 | 🔴 |
| `FileInputStream` / `FileOutputStream` | Core File Kit `fs` (`@ohos.file.fs`) | 文件读写 | 🟢 |
| `Environment.getExternalStorageDirectory` | Core File Kit `fs` (`@ohos.file.fs`) + 申请 `ohos.permission.READ/WRITE_MEDIA` | 外部存储访问，权限管控更严格 | 🟡 |
| `KeyStore` / `EncryptedSharedPreferences` | Universal Keystore Kit `HUKS` (`@ohos.security.huks`) | 硬件级密钥存储，安全敏感场景必备 | 🔴 |

---

## 五、媒体能力

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `MediaPlayer` / `ExoPlayer` | Media Kit `AVPlayer` (`@ohos.multimedia.media`) | 音频/视频播放 | 🟡 |
| `MediaRecorder` | Media Kit `AVRecorder` | 音视频录制 | 🟡 |
| `AudioRecord` | Audio Kit `AudioCapturer` (`@ohos.multimedia.audio`) | 音频采集/录音 | 🟡 |
| `AudioManager` / `AudioFocusRequest` | Audio Kit `AudioManager` + `AudioRenderer.setInterruptMode(InterruptMode)` (`@ohos.multimedia.audio`) | 音量管理 + 音频焦点（HarmonyOS 通过 InterruptMode 枚举控制打断行为，无 requestAudioFocus 对应方法） | 🔴 |
| `MediaSession` / `MediaController` | AVSession Kit `AVSession` (`@ohos.multimedia.avsession`) | 媒体会话控制（播控中心） | 🟡 |
| `MediaCodec` | Media Kit `VideoDecoder` / `AudioDecoder` | 硬件编解码，较底层 | 🔴 |
| `BitmapFactory`（平台图片解码） | Image Kit `image` (`@ohos.multimedia.image`) | 图片解码/像素操作 | 🟡 |
| `Glide` / `Picasso` / `Coil`（第三方图片库） | ArkUI `Image` 组件 + `image` Kit，或等待社区生态 | ⚠️ 暂无功能对等的官方图片加载库（含缓存/生命周期），需自建或使用社区方案 | 🔴 |
| `SoundPool`（短音效池） | Media Kit `SoundPool`（`media.createSoundPool()`，`@ohos.multimedia.media`） | 低延迟短音效播放，实例通过 media.createSoundPool() 创建 | 🟡 |
| `CameraManager` / `Camera2` / `CameraX` | Camera Kit `CameraManager` | 完整相机设备控制 | 🔴 |
| `CameraX ImageCapture` / 系统相机 Intent | Camera Kit `cameraPicker` | 轻量 Picker，优先推荐 | 🟡 |

---

## 六、系统服务与硬件

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `FusedLocationProviderClient` / `LocationManager` | Location Kit `geoLocationManager` (`@ohos.geoLocationManager`) | 融合定位/系统定位 | 🟡 |
| `SensorManager` | Sensor Service Kit (`@ohos.sensor`) | 加速度/陀螺仪/光线/磁力计等 | 🟢 |
| `Vibrator` / `VibrationEffect` | Sensor Service Kit (`@ohos.vibrator`) | 震动/触觉反馈 | 🟢 |
| `BluetoothAdapter` / `BluetoothLeScanner` | Connectivity Kit (`@ohos.bluetooth.ble`) | 蓝牙/BLE 扫描连接 | 🟡 |
| `NfcAdapter` | Connectivity Kit `nfcController` (`@ohos.nfc.controller`) | NFC 开关与标签读写 | 🟡 |
| `TelephonyManager` | Telephony Kit (`@ohos.telephony.sim`) | 电话/SIM 卡信息 | 🟡 |
| `ClipboardManager` | Basic Services Kit `pasteboard` (`@ohos.pasteboard`) | 剪贴板读写 | 🟢 |
| `PackageManager` | Bundle Manager Kit `bundleManager` (`@ohos.bundle.bundleManager`) | 应用包信息查询 | 🟡 |

---

## 七、后台任务与生命周期

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `Service`（前台服务） | Background Tasks Kit `backgroundTaskManager` 持续任务 (`@ohos.resourceschedule.backgroundTaskManager`) + `ServiceExtensionAbility` | 前台 Service 需申请持续任务类型，系统管控严格 | 🔴 |
| `WorkManager` / `JobScheduler`（延迟/约束任务） | Background Tasks Kit `workScheduler` (`@ohos.resourceschedule.workScheduler`) | ⚠️ 与 Android 机制差异大，任务调度策略需重新评估 | 🔴 |
| `AlarmManager`（定时/精确闹钟） | Background Tasks Kit `reminderAgentManager` (`@ohos.reminderAgentManager`) | 代理提醒（通知型），⚠️ 无精确到毫秒的静默唤醒能力，高频精确定时需重新设计 | 🔴 |
| `Handler` / `Looper` | ArkTS `taskpool` / `setInterval` / `setTimeout` | 主线程消息调度 | 🟡 |
| `AsyncTask`（已废弃）/ `Thread` | ArkTS `taskpool` / `worker` | `taskpool` 轻量并发，`worker` 独立线程 | 🟡 |
| Kotlin `Coroutines` / `Flow` | ArkTS `async/await` + `taskpool` | 协程/响应式流，ArkTS 原生支持 async/await，复杂数据流需自建 Observable 模式 | 🟡 |
| `PowerManager.WakeLock` | Basic Services Kit `runningLock` (`@ohos.runningLock`) | 持锁防休眠 | 🟡 |
| `AppWidgetProvider` / `RemoteViews` | Form Kit `FormExtensionAbility` | 服务卡片，鸿蒙重点生态特性，机制差异显著 | 🔴 |

---

## 八、通知与推送

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `NotificationManager` / `NotificationCompat` | Notification Kit (`@ohos.notificationManager`) | 系统本地通知 | 🟡 |
| `FirebaseMessaging` / `FCM` | Push Kit (`pushService`) | 远程消息推送 | 🟡 |

---

## 九、广播与系统事件（原 `BroadcastReceiver`）

> ⚠️ HarmonyOS 无统一广播机制，按具体事件对应不同 API，需逐一确认。

| Android 系统广播 | HarmonyOS 对应 | 说明 |
|---|---|---|
| `ACTION_BOOT_COMPLETED` | `commonEventManager` `COMMON_EVENT_BOOT_COMPLETED` | 开机完成 |
| `ACTION_BATTERY_LOW` / `BATTERY_CHANGED` | `batteryInfo` + `commonEventManager` 电量事件 | 电量变化 |
| `ACTION_SCREEN_ON` / `ACTION_SCREEN_OFF` | `commonEventManager` `COMMON_EVENT_SCREEN_ON/OFF` | 屏幕亮灭 |
| `ACTION_CONNECTIVITY_CHANGE` | `connection.on('netAvailable'/'netLost')` | 网络状态变化 |
| `ACTION_PACKAGE_ADDED` / `REMOVED` | `commonEventManager` `COMMON_EVENT_PACKAGE_ADDED/REMOVED` | 应用安装/卸载 |
| 自定义广播（应用内） | ArkTS `EventEmitter` / `Emitter` (`@ohos.events.emitter`) | 应用内事件总线 |

---

## 十、权限与安全

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `ContextCompat.checkSelfPermission` / `ActivityCompat.requestPermissions` | Ability Kit `abilityAccessCtrl` (`@ohos.abilityAccessCtrl`) | 运行时权限申请 | 🟡 |
| `BiometricPrompt` / `FingerprintManager` | UserAuth Kit (`@ohos.userIAM.userAuth`) | 生物认证（指纹/人脸/PIN） | 🟡 |

---

## 十一、WebView 与 Web 能力

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `WebView` / `WebViewClient` / `WebChromeClient` | ArkWeb `WebviewController` + `Web` 组件 | 内嵌 Web 页面，JS Bridge 机制有差异 | 🟡 |

---

## 十二、调试与诊断

| Android API / 类名 | HarmonyOS Kit / API | 说明 | 复杂度 |
|---|---|---|---|
| `Log.d/e/i/w/v` | Performance Analysis Kit `hilog` (`@ohos.hilog`) | 日志系统，tag/domain 机制不同，需适配 | 🟢 |
| `android.os.Trace`（systrace 打点） | Performance Analysis Kit `hiTraceMeter` (`@ohos.hiTraceMeter`) | 性能耗时打点，`hiTraceMeter.startTrace` / `finishTrace` 对应 `Trace.beginSection` / `endSection` | 🟡 |
| `android.os.Debug`（`startMethodTracing`） | Performance Analysis Kit `hiTraceChain` (`@ohos.hiTraceChain`) | 分布式调用链跟踪，⚠️ 与 Android 方法追踪机制差异较大，非直接对等 | 🔴 |

---

**合计覆盖：约 86 个映射条目，涵盖 12 个能力域。**
