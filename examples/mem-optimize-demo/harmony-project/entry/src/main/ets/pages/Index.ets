import { MemoryPressureService } from '../services/MemoryPressureService';

@Entry
@Component
struct Index {
  @State status: string = '尚未制造内存压力';
  private service: MemoryPressureService = MemoryPressureService.getInstance();

  private createDemoPressure(): void {
    const chunk: string = 'MEMOPT-DEMO-PAYLOAD-';
    // 20 ASCII characters per chunk: 209715 * 20 + 4 = 4 MiB of source text.
    const payload: string = chunk.repeat(209715) + 'MEMO';
    this.service.loadSessionCopies(payload);
    this.service.allocatePreviewBuffer();
    this.service.populateTileCache();
    this.status = `已创建合成内存压力：${this.service.getSummary()}`;
  }

  build() {
    Column({ space: 16 }) {
      Text('MemOptimize 合成实验工程')
        .fontSize(24)
        .fontWeight(FontWeight.Bold)

      Text(this.status)
        .fontSize(15)

      Button('制造内存压力')
        .onClick(() => this.createDemoPressure())

      Button('释放页面资源（保留缓存问题）')
        .onClick(() => {
          this.service.releasePageResources();
          this.status = `页面资源已释放：${this.service.getSummary()}`;
        })

      Button('清理全部数据')
        .onClick(() => {
          this.service.clearAll();
          this.status = `全部清理：${this.service.getSummary()}`;
        })
    }
    .width('100%')
    .height('100%')
    .justifyContent(FlexAlign.Center)
    .padding(24)
  }
}
