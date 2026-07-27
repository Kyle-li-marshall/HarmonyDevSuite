export interface BenchmarkCaseOption {
  id: string
  name: string
}

export const benchmarkCases: readonly BenchmarkCaseOption[] = [
  { id: 'headline-duel-full-small-app', name: 'Headline Duel · full small app' },
  { id: 'sdk-newpipe-extractor-core', name: 'NewPipeExtractor · SDK core' },
  { id: 'newpipe-live-list-live-detail', name: 'NewPipe · Live → live detail' },
  { id: 'jetcaster-home-detail', name: 'Jetcaster · home/detail' },
  { id: 'jetcaster-player-flow', name: 'Jetcaster · player flow' },
  { id: 'nia-topic-bookmark-slice', name: 'NowInAndroid · topic/bookmark' },
  {
    id: 'mifos-mobile-accounts-list-detail-nav',
    name: 'Mifos Mobile · XML accounts → CMP/KMP',
  },
  { id: 'goodweather-home-weather', name: 'GoodWeather · 首页' },
  {
    id: 'funnytranslation-basic-translate-settings',
    name: 'FunnyTranslation · translate/settings',
  },
]

export function findBenchmarkCase(
  id: string,
): BenchmarkCaseOption | undefined {
  return benchmarkCases.find(item => item.id === id)
}
