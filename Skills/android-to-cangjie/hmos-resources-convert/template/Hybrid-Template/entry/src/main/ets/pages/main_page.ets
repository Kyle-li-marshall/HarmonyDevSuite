import { CJHybridComponentV2 } from '@cangjie/cjhybridview';

@Entry
@Component
struct MainPage {
  @State message: string = 'Hello World';

  build() {
    Column() {
      CJHybridComponentV2({
        library: 'ohos_app_cangjie_entry',
        component: 'MainPage'
      })
    }
    .height('100%')
    .width('100%')
  }
}
