export interface FeatureTreeNode {
  id: string
  label: string
  path: string[]
  level: number
  rawIdentifier?: string
  sourceFile?: string
  sourceFiles?: string[]
  sourceSection?: string
  children?: FeatureTreeNode[]
}

function isRecord(value: unknown): value is Record<string, any> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function firstArray(...values: unknown[]): any[] {
  for (const value of values) {
    if (Array.isArray(value)) return value
  }
  return []
}

function candidateRoots(value: any): any[] {
  if (Array.isArray(value)) return value
  if (!isRecord(value)) return []

  const direct = firstArray(value.tree, value.feature_tree, value.featureTree, value.features, value.nodes)
  if (direct.length) return direct

  for (const key of ['feature_tree', 'featureTree', 'data', 'root']) {
    const nested = value[key]
    if (Array.isArray(nested)) return nested
    if (isRecord(nested)) {
      const nestedRoots = firstArray(nested.tree, nested.children, nested.features, nested.nodes)
      if (nestedRoots.length) return nestedRoots
      if (looksLikeFeatureNode(nested)) return [nested]
    }
  }

  if (Array.isArray(value.children)) return [value]
  if (looksLikeFeatureNode(value)) return [value]
  return []
}

function looksLikeFeatureNode(value: Record<string, any>): boolean {
  return ['name', 'title', 'label', 'raw_identifier', 'id'].some(key => typeof value[key] === 'string')
}

function parseLevel(rawLevel: unknown, fallback: number): number {
  if (typeof rawLevel === 'number' && Number.isFinite(rawLevel)) return rawLevel
  if (typeof rawLevel === 'string') {
    const exact = Number(rawLevel)
    if (Number.isFinite(exact)) return exact
    const match = rawLevel.match(/\d+/)
    if (match) return Number(match[0])
  }
  return fallback
}

function normalizeSourceFiles(raw: any): string[] | undefined {
  const values = firstArray(raw?.source_files, raw?.sourceFiles)
  const files = values
    .map((item: any) => {
      if (typeof item === 'string') return item
      if (isRecord(item) && typeof item.path === 'string') return item.path
      if (isRecord(item) && typeof item.file === 'string') return item.file
      return ''
    })
    .filter(Boolean)
  return files.length ? files : undefined
}

export function normalizeFeatureNode(raw: any, parentPath: string[], indexPath: string): FeatureTreeNode {
  const label = String(raw?.name || raw?.title || raw?.label || raw?.raw_identifier || raw?.id || `未命名节点${indexPath}`)
  const path = [...parentPath, label]
  const childrenRaw = firstArray(raw?.children, raw?.child_features, raw?.childFeatures, raw?.features, raw?.nodes)
  const id = `${indexPath}:${path.join('/')}`
  const sourceFiles = normalizeSourceFiles(raw)
  const node: FeatureTreeNode = {
    id,
    label,
    path,
    level: parseLevel(raw?.level, path.length),
    rawIdentifier: typeof raw?.raw_identifier === 'string' ? raw.raw_identifier : typeof raw?.rawIdentifier === 'string' ? raw.rawIdentifier : undefined,
    sourceFile: typeof raw?.source_file === 'string' ? raw.source_file : typeof raw?.sourceFile === 'string' ? raw.sourceFile : undefined,
    sourceFiles,
    sourceSection: typeof raw?.source_section === 'string' ? raw.source_section : typeof raw?.sourceSection === 'string' ? raw.sourceSection : undefined,
  }
  if (childrenRaw.length) {
    node.children = childrenRaw.map((child: any, i: number) => normalizeFeatureNode(child, path, `${indexPath}.${i}`))
  }
  return node
}

export function normalizeFeatureTree(data: any): FeatureTreeNode[] {
  return candidateRoots(data).map((node: any, i: number) => normalizeFeatureNode(node, [], String(i)))
}
