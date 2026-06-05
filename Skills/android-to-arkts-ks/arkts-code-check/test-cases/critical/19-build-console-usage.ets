// ArkTS Code Review - 测试用例：detect_build_console_usage（回调误报修复验证）
// 预期：应检测出 1 个违规（直接在 build() 顶层使用 console）
// 回调内 console 全部合法，期望 0 个误报

@Entry
@Component
struct BuildConsoleTest {
  @State count: number = 0

  build() {
    // ❌ Case 1: build() 顶层直接使用 console — 应报告
    console.log('render triggered')

    Column() {
      // ✅ Case 2: onClick 回调内 — 合法，不报告
      Button('Click Me')
        .onClick(() => {
          console.log('button clicked')
          console.info('count:', this.count)
        })

      // ✅ Case 3: onReady 回调内 — 合法，不报告
      RichEditor({})
        .onReady(() => {
          console.log('editor ready')
        })

      // ✅ Case 4: forEach 回调内 — 合法，不报告
      ForEach([1, 2, 3], (item: number) => {
        Text(`${item}`)
          .onClick(() => {
            console.log('item clicked:', item)
          })
      })

      // ✅ Case 5: 多层嵌套回调内 — 合法，不报告
      Button('Deep')
        .onTouch((event: TouchEvent) => {
          if (event.type === TouchType.Down) {
            console.warn('touch down')
          }
        })

      // ✅ Case 6: 单行完整回调 — 合法，不报告
      Button('Inline').onClick(() => { console.log('inline') })
    }
  }
}
