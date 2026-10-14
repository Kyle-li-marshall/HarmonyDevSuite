import { AbilityConstant, UIAbility, Want } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
import { hilog } from '@kit.PerformanceAnalysisKit';

export default class EntryAbility extends UIAbility {
  onCreate(_want: Want, _launchParam: AbilityConstant.LaunchParam): void {
    let checksum: number = 0;
    for (let index: number = 0; index < 250000; index++) {
      checksum = (checksum + index) % 1000003;
    }
    hilog.info(0x0000, 'HyperStartupDemo', 'startup checksum %{public}d', checksum);
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index');
  }
}
