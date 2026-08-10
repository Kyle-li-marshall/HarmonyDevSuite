/**
 * capture-mobile.mjs
 *
 * 使用 Playwright 以手机模式截图并获取布局树（架构格式）。
 *
 * 浏览器优先级: Chrome → Edge → Chromium
 *
 * 用法:
 *   node capture-mobile.mjs                        # 默认 http://localhost:5173/
 *   node capture-mobile.mjs http://localhost:5174/
 *
 * 产出文件:
 *   page-screenshot-mobile.png       整页截图 (CSS 像素分辨率)
 *   layout-tree-arch-mobile.json    架构格式布局树 (attributes + children)
 */

import { chromium } from 'playwright'
import fs from 'fs'
import path from 'path'

const URL = process.argv[2] || 'http://localhost:5173/'
const OUT_DIR = process.cwd()

// ── 手机模式参数 (模拟 iPhone 14 Pro) ──────────────────────────────
// deviceScaleFactor=1: 截图分辨率 = CSS 像素, 与布局树坐标一致
const DEVICE = {
  viewport: { width: 393, height: 852 },
  deviceScaleFactor: 1,
  isMobile: true,
  hasTouch: true,
  userAgent:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) ' +
    'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1',
}

// ── 浏览器启动: 优先 Chrome, 其次 Edge, 最后 Chromium ─────────────
async function launchBrowser() {
  const channels = ['chrome', 'msedge', null] // null = 系统自带 Chromium
  for (const ch of channels) {
    try {
      const browser = await chromium.launch(
        ch ? { channel: ch } : undefined
      )
      console.log(`[capture] 浏览器: ${ch || 'chromium'}`)
      return browser
    } catch (e) {
      console.log(`[capture] ${ch || 'chromium'} 不可用, 尝试下一个...`);
    }
  }
  throw new Error('无法启动任何浏览器 (chrome / msedge / chromium)')
}

// ── 工具函数 ───────────────────────────────────────────────────────
function round2(v) {
  return Math.round(v * 100) / 100
}

/** 归一化 hex 或 rgba/rgb → #AARRGGBB, 如 rgba(255,255,255,1) → #FFFFFFFF */
function cssColorToHex(css) {
  if (!css || typeof css !== 'string') return '#00000000'
  const s = css.trim()
  if (s.startsWith('#')) {
    const h = s.slice(1)
    let r, g, b, a = 255
    if (h.length === 3) {
      r = parseInt(h[0] + h[0], 16)
      g = parseInt(h[1] + h[1], 16)
      b = parseInt(h[2] + h[2], 16)
    } else if (h.length === 6) {
      r = parseInt(h.slice(0, 2), 16)
      g = parseInt(h.slice(2, 4), 16)
      b = parseInt(h.slice(4, 6), 16)
    } else if (h.length === 8) {
      // #AARRGGBB (buildLayoutTree 内 resolveCssColor 输出格式)
      a = parseInt(h.slice(0, 2), 16)
      r = parseInt(h.slice(2, 4), 16)
      g = parseInt(h.slice(4, 6), 16)
      b = parseInt(h.slice(6, 8), 16)
    } else {
      return '#00000000'
    }
    const toHex = (v) => v.toString(16).padStart(2, '0').toUpperCase()
    return '#' + toHex(a) + toHex(r) + toHex(g) + toHex(b)
  }
  const m = s.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/)
  if (!m) return '#00000000'
  const r = parseInt(m[1])
  const g = parseInt(m[2])
  const b = parseInt(m[3])
  const a = m[4] !== undefined ? parseFloat(m[4]) : 1
  const toHex = (v) => v.toString(16).padStart(2, '0').toUpperCase()
  return '#' + toHex(Math.round(a * 255)) + toHex(r) + toHex(g) + toHex(b)
}

const BORDER_STYLE_MAP = {
  none: 'BorderStyle.None',
  solid: 'BorderStyle.Solid',
  dashed: 'BorderStyle.Dashed',
  dotted: 'BorderStyle.Dotted',
  double: 'BorderStyle.Double',
}

// ── 主流程 ─────────────────────────────────────────────────────────
async function main() {
  const browser = await launchBrowser()

  const context = await browser.newContext({
    viewport: DEVICE.viewport,
    deviceScaleFactor: DEVICE.deviceScaleFactor,
    isMobile: DEVICE.isMobile,
    hasTouch: DEVICE.hasTouch,
    userAgent: DEVICE.userAgent,
  })

  const page = await context.newPage()
  console.log(`[capture] 导航到 ${URL}`)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)

  // ── 截图 ──
  const screenshotPath = path.join(OUT_DIR, 'page-screenshot-mobile.png')
  await page.screenshot({ path: screenshotPath, fullPage: true })
  console.log(`[capture] 截图已保存: ${screenshotPath}`)

  // ── 获取布局树 ──
  const layoutTree = await page.evaluate(buildLayoutTree)

  // ── 转换为架构格式 ──
  const archTree = toArch(layoutTree, true)

  const archPath = path.join(OUT_DIR, 'layout-tree-arch-mobile.json')
  fs.writeFileSync(archPath, JSON.stringify(archTree, null, 2), 'utf8')
  console.log(`[capture] 架构格式布局树已保存: ${archPath}`)

  await browser.close()
  console.log('[capture] 完成')
}

// ── 页面内执行: 遍历 DOM, 采集布局 + 文本 + 图片信息 ──────────────
function buildLayoutTree() {
  function round2(v) {
    return Math.round(v * 100) / 100
  }

  // 解析任意 CSS 颜色字符串(rgba/hsl/oklab/oklch/color-mix 等) → #AARRGGBB
  // 优先用 canvas 2d context 让浏览器引擎解析; msedge 对 oklab() 等不归一化,
  // 退而用手动 oklab→sRGB 转换兜底, 保证与渲染一致。
  let _colorCtx = null
  function toHex8(r, g, b, a) {
    const clamp = (v) => Math.max(0, Math.min(255, Math.round(v)))
    const h = (v) => clamp(v).toString(16).padStart(2, '0').toUpperCase()
    return '#' + h(a * 255) + h(r) + h(g) + h(b)
  }
  // oklab(L a b) → [r,g,b] sRGB (0..255)
  // 使用 W3C 标准 oklab→linear-sRGB 矩阵 (Björn Ottosson 原始公式)
  function oklabToSrgb(L, a, b) {
    const l_ = L + 0.3963377774 * a + 0.2158037573 * b
    const m_ = L - 0.1055613458 * a - 0.0638541728 * b
    const s_ = L - 0.0894841775 * a - 1.2914855480 * b
    const l = l_ ** 3
    const m = m_ ** 3
    const s = s_ ** 3
    const r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    const g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    const bb = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    // linear → sRGB gamma (先 clamp 到 [0,1], 防止越界 oklab 颜色产生非法值)
    const gam = (c) => {
      const v = Math.max(0, Math.min(1, c))
      return v <= 0.0031308049353532263
        ? 12.92 * v
        : 1.055 * Math.pow(v, 1 / 2.4) - 0.055
    }
    return [gam(r) * 255, gam(g) * 255, gam(bb) * 255]
  }
  function resolveCssColor(css) {
    if (!css || typeof css !== 'string') return '#00000000'
    const s = css.trim()
    if (s.startsWith('#')) return s
    // rgba?(...)
    let m = s.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/)
    if (m) {
      const r = parseInt(m[1]), g = parseInt(m[2]), b = parseInt(m[3])
      const a = m[4] !== undefined ? parseFloat(m[4]) : 1
      return toHex8(r, g, b, a)
    }
    // oklab(L a b / alpha)
    m = s.match(/^oklab\(([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)(?:\s*\/\s*([\d.%]+))?\)$/)
    if (m) {
      const L = parseFloat(m[1])
      const a = parseFloat(m[2])
      const b = parseFloat(m[3])
      let alpha = 1
      if (m[4] !== undefined) {
        alpha = m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4])
      }
      const [r, g, bb] = oklabToSrgb(L, a, b)
      return toHex8(r, g, bb, alpha)
    }
    // oklch(L C H / alpha)
    m = s.match(/^oklch\(([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)(?:\s*\/\s*([\d.%]+))?\)$/)
    if (m) {
      const L = parseFloat(m[1])
      const C = parseFloat(m[2])
      const H = parseFloat(m[3]) * Math.PI / 180
      const a = C * Math.cos(H)
      const b = C * Math.sin(H)
      let alpha = 1
      if (m[4] !== undefined) {
        alpha = m[4].endsWith('%') ? parseFloat(m[4]) / 100 : parseFloat(m[4])
      }
      const [r, g, bb] = oklabToSrgb(L, a, b)
      return toHex8(r, g, bb, alpha)
    }
    // 兜底: 尝试 canvas fillStyle
    try {
      if (!_colorCtx) {
        const c = document.createElement('canvas')
        c.width = 1
        c.height = 1
        _colorCtx = c.getContext('2d')
      }
      _colorCtx.fillStyle = '#00000000'
      _colorCtx.fillStyle = s
      const v = _colorCtx.fillStyle
      if (/^rgba?\(/.test(v)) {
        const cm = v.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)$/)
        if (cm) {
          const r = parseInt(cm[1]), g = parseInt(cm[2]), b = parseInt(cm[3])
          const a = cm[4] !== undefined ? parseFloat(cm[4]) : 1
          return toHex8(r, g, b, a)
        }
      }
      if (/^#/.test(v)) return v
    } catch (e) {
      // ignore
    }
    return '#00000000'
  }

  function buildNode(el, id, parentId) {
    const rect = el.getBoundingClientRect()
    const cs = window.getComputedStyle(el)
    const tag = el.tagName.toLowerCase()

    const node = {
      id,
      parentId,
      tag,
      rect: {
        x: round2(rect.x),
        y: round2(rect.y),
        width: round2(rect.width),
        height: round2(rect.height),
      },
      style: {
        display: cs.display,
        position: cs.position,
        zIndex: cs.zIndex,
      },
      extra: {
        opacity: parseFloat(cs.opacity),
        visibility: cs.visibility,
        backgroundColor: resolveCssColor(cs.backgroundColor),
        borderColor: resolveCssColor(cs.borderTopColor),
        borderWidth: parseFloat(cs.borderTopWidth) || 0,
        borderRadius: {
          topLeft: parseFloat(cs.borderTopLeftRadius) || 0,
          topRight: parseFloat(cs.borderTopRightRadius) || 0,
          bottomLeft: parseFloat(cs.borderBottomLeftRadius) || 0,
          bottomRight: parseFloat(cs.borderBottomRightRadius) || 0,
        },
        borderStyle: cs.borderTopStyle,
        margin: { top: parseFloat(cs.marginTop) || 0 },
        padding: { top: parseFloat(cs.paddingTop) || 0 },
      },
      children: [],
    }

    // 文本节点: 元素有直接文本内容
    let directText = ''
    for (const child of el.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        directText += child.textContent
      }
    }
    directText = directText.trim()
    if (directText) {
      node.textInfo = {
        text: directText,
        color: resolveCssColor(cs.color),
        fontSize: parseFloat(cs.fontSize) || 0,
        fontStyle: cs.fontStyle,
        fontWeight: cs.fontWeight,
        fontFamily: cs.fontFamily,
        lineHeight:
          cs.lineHeight === 'normal' ? 0 : parseFloat(cs.lineHeight) || 0,
        letterSpacing: parseFloat(cs.letterSpacing) || 0,
        textAlign: cs.textAlign,
        textOverflow: cs.textOverflow,
        whiteSpace: cs.whiteSpace,
      }
    }

    // 图片节点
    if (tag === 'img') {
      node.imgInfo = {
        src: el.getAttribute('src') || '',
        alt: el.getAttribute('alt') || '',
      }
    }

    let childId = id + 1
    for (const child of el.children) {
      const childNode = buildNode(child, childId, id)
      node.children.push(childNode)
      childId = childNode._maxId + 1
    }
    node._maxId = Math.max(childId - 1, id)
    return node
  }

  const root = document.getElementById('root')
  if (!root) return { error: 'root not found' }
  return buildNode(root, 0, null)
}

// ── 将采集的布局树转换为架构格式 ──────────────────────────────────
function toArch(node, isRoot) {
  const r = node.rect
  const ex = node.extra || {}
  const ti = node.textInfo
  const isText = !!ti
  const isImg = node.tag === 'img' && node.imgInfo

  // 类型判定
  let type
  if (isRoot) type = 'root'
  else if (isText) type = 'Text'
  else if (isImg) type = 'Image'
  else type = node.tag || 'div'

  const marginVal = ex.margin ? ex.margin.top : 0
  const paddingVal = ex.padding ? ex.padding.top : 0
  const visible =
    ex.visibility !== 'hidden' && ex.visibility !== 'collapse'
      ? 'true'
      : 'false'
  const bStyle =
    BORDER_STYLE_MAP[ex.borderStyle] || 'BorderStyle.Solid'

  const attrs = {
    type,
    id: String(node.id),
    bounds: `[${round2(r.x)},${round2(r.y)}][${round2(r.x + r.width)},${round2(r.y + r.height)}]`,
    width: round2(r.width).toFixed(6),
    height: round2(r.height).toFixed(6),
    opacity: ex.opacity !== undefined ? ex.opacity : 1,
    visible,
    zIndex: parseInt(node.style?.zIndex) || 0,
    backgroundColor: cssColorToHex(ex.backgroundColor),
    blur: 0,
    borderColor: cssColorToHex(ex.borderColor),
    borderWidth: `${round2(ex.borderWidth || 0).toFixed(2)}px`,
    borderRadius: {
      topLeft: `${round2(ex.borderRadius?.topLeft || 0).toFixed(2)}px`,
      topRight: `${round2(ex.borderRadius?.topRight || 0).toFixed(2)}px`,
      bottomLeft: `${round2(ex.borderRadius?.bottomLeft || 0).toFixed(2)}px`,
      bottomRight: `${round2(ex.borderRadius?.bottomRight || 0).toFixed(2)}px`,
    },
    borderStyle: bStyle,
    margin: `${round2(marginVal).toFixed(2)}px`,
    padding: `${round2(paddingVal).toFixed(2)}px`,
  }

  // 文本属性 (直接用浏览器原始值, 不做枚举映射)
  if (isText) {
    attrs.text = ti.text
    attrs.fontColor = cssColorToHex(ti.color)
    attrs.fontSize = `${round2(ti.fontSize).toFixed(2)}fp`
    attrs.fontStyle = ti.fontStyle
    attrs.fontWeight = ti.fontWeight
    attrs.fontFamily = ti.fontFamily || 'sans-serif'
    attrs.lineHeight = `${round2(ti.lineHeight).toFixed(2)}px`
    attrs.letterSpacing = `${round2(ti.letterSpacing).toFixed(2)}px`
    attrs.textAlign = ti.textAlign
    attrs.maxLines = ti.whiteSpace === 'nowrap' ? '1' : '4294967295'
    attrs.textOverflow = ti.textOverflow
  }

  // 图片属性
  if (isImg) {
    attrs.src = node.imgInfo.src
    attrs.alt = node.imgInfo.alt || ''
  }

  return {
    attributes: attrs,
    children: (node.children || []).map((c) => toArch(c, false)),
  }
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
