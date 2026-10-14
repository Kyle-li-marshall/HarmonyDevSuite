@Entry
@Component
struct Index {
  @State count: number = 0;

  build() {
    Column({ space: 20 }) {
      Text('HyperStartup 验收工程')
        .fontSize(25)
        .fontWeight(FontWeight.Bold)

      Text(`页面已启动，点击次数：${this.count}`)
        .fontSize(18)

      Button('点击验证交互')
        .onClick(() => {
          this.count += 1;
        })
    }
    .width('100%')
    .height('100%')
    .justifyContent(FlexAlign.Center)
    .padding(24)
  }
}
