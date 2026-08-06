/**
 * 流程图节点统一配置
 *
 * 将节点 ID 到图标、颜色主题、布局顺序的映射集中管理，
 * 新增节点类型只需在此文件添加一条配置记录。
 */
import {
  Check,
  Coin,
  Connection,
  DataAnalysis,
  Document,
  Grid,
  Histogram,
  Tickets,
  VideoPlay,
} from '@element-plus/icons-vue'

export interface NodeAccent {
  key: string
  color: string
  soft: string
  ring: string
}

export interface PipelineNodeConfig {
  id: string
  icon: any
  accent: NodeAccent
  /** 主行布局顺序，undefined 表示分支节点 */
  layoutOrder?: number
}

/** 默认颜色主题（蓝色系） */
const DEFAULT_ACCENT: NodeAccent = {
  key: 'blue',
  color: '#2c7be5',
  soft: 'rgba(44,123,229,0.10)',
  ring: 'rgba(44,123,229,0.18)',
}

/** 默认节点配置（未知节点类型回退使用） */
const DEFAULT_CONFIG: PipelineNodeConfig = {
  id: '',
  icon: DataAnalysis,
  accent: DEFAULT_ACCENT,
}

/** 统一的节点配置表 */
export const PIPELINE_NODE_CONFIGS: Record<string, PipelineNodeConfig> = {
  analyze: {
    id: 'analyze',
    icon: Histogram,
    accent: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  },
  migrate: {
    id: 'migrate',
    icon: Coin,
    accent: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  },
  'scope-bind': {
    id: 'scope-bind',
    icon: Check,
    accent: { key: 'green', color: '#25b878', soft: 'rgba(37,184,120,0.10)', ring: 'rgba(37,184,120,0.18)' },
    layoutOrder: 0,
  },
  'diff-analyze': {
    id: 'diff-analyze',
    icon: Histogram,
    accent: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
    layoutOrder: 1,
  },
  validate: {
    id: 'validate',
    icon: Connection,
    accent: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
    layoutOrder: 3,
  },
  'incremental-migrate': {
    id: 'incremental-migrate',
    icon: Coin,
    accent: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
    layoutOrder: 2,
  },
  'test-design': {
    id: 'test-design',
    icon: Tickets,
    accent: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  },
  'test-execution': {
    id: 'test-execution',
    icon: VideoPlay,
    accent: { key: 'cyan', color: '#1aa6b7', soft: 'rgba(26,166,183,0.10)', ring: 'rgba(26,166,183,0.18)' },
    layoutOrder: 4,
  },
  report: {
    id: 'report',
    icon: Document,
    accent: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
    layoutOrder: 5,
  },
  'figma-baseline': {
    id: 'figma-baseline',
    icon: DataAnalysis,
    accent: { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  },
  compare: {
    id: 'compare',
    icon: Histogram,
    accent: { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  },
  'figma-fetch': {
    id: 'figma-fetch',
    icon: DataAnalysis,
    accent: { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  },
  'react-preview': {
    id: 'react-preview',
    icon: VideoPlay,
    accent: { key: 'cyan', color: '#00BCD4', soft: 'rgba(0,188,212,0.10)', ring: 'rgba(0,188,212,0.18)' },
  },
  'ui-generate': {
    id: 'ui-generate',
    icon: Coin,
    accent: { key: 'purple', color: '#7d52d9', soft: 'rgba(125,82,217,0.10)', ring: 'rgba(125,82,217,0.18)' },
  },
  build: {
    id: 'build',
    icon: Connection,
    accent: { key: 'blue', color: '#2c7be5', soft: 'rgba(44,123,229,0.10)', ring: 'rgba(44,123,229,0.18)' },
  },
  'fidelity-score': {
    id: 'fidelity-score',
    icon: Histogram,
    accent: { key: 'green', color: '#25b878', soft: 'rgba(37,184,120,0.10)', ring: 'rgba(37,184,120,0.18)' },
  },
  'layout-eval': {
    id: 'layout-eval',
    icon: Grid,
    accent: { key: 'blue', color: '#3B82F6', soft: 'rgba(59,130,246,0.10)', ring: 'rgba(59,130,246,0.18)' },
  },
}

/** 获取节点配置（未知节点回退到默认配置） */
export function getNodeConfig(nodeId: string): PipelineNodeConfig {
  const config = PIPELINE_NODE_CONFIGS[nodeId]
  if (!config) {
    return { ...DEFAULT_CONFIG, id: nodeId }
  }
  return config
}

/** 获取主行布局顺序（按 layoutOrder 排序的节点 ID 数组） */
export function getMainRowOrder(): string[] {
  return Object.values(PIPELINE_NODE_CONFIGS)
    .filter(config => config.layoutOrder !== undefined)
    .sort((a, b) => (a.layoutOrder ?? 0) - (b.layoutOrder ?? 0))
    .map(config => config.id)
}
