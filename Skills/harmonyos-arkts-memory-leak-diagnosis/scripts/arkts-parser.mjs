#!/usr/bin/env node
/**
 * arkts-parser.mjs - TypeScript AST parser for ArkTS (.ets) files
 *
 * Usage:
 *   node arkts-parser.mjs <file1.ets> <file2.ets> ... [--output=results.json]
 *
 * Extracts structured information from ArkTS source files using the
 * TypeScript Compiler API with ArkTS-specific preprocessing.
 */

import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { resolve, relative, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import process from 'node:process';

const __dirname = dirname(fileURLToPath(import.meta.url));

// ---------------------------------------------------------------------------
// Dynamic import of typescript – graceful failure if not installed
// ---------------------------------------------------------------------------
let ts;
try {
  ts = await import('typescript');
} catch {
  console.error(JSON.stringify({
    error: 'typescript package not installed. Run: cd scripts && npm install',
  }));
  process.exit(1);
}

// ---------------------------------------------------------------------------
// CLI argument parsing
// ---------------------------------------------------------------------------
const args = process.argv.slice(2);
const files = [];
let outputPath = null;

for (const arg of args) {
  if (arg.startsWith('--output=')) {
    outputPath = arg.slice('--output='.length);
  } else {
    files.push(resolve(arg));
  }
}

if (files.length === 0) {
  console.error(JSON.stringify({ error: 'No input files provided.' }));
  console.error('Usage: node arkts-parser.mjs <file1.ets> ... [--output=results.json]');
  process.exit(1);
}

// ---------------------------------------------------------------------------
// ArkTS → TypeScript preprocessing
// ---------------------------------------------------------------------------

/**
 * Replace ArkTS-specific syntax so the TypeScript parser can handle it.
 * Preserves arrow functions, closures, and `this` references inside build() / @Builder bodies.
 */
function preprocessArkTS(source) {
  let result = source;

  // 1) struct → class  (only when preceded by decorators/export)
  result = result.replace(
    /(^[\t ]*)(export\s+)?struct\s+(\w+)/gm,
    '$1$2class $3'
  );

  // 2) Replace build() and @Builder method bodies:
  //    Strip UI DSL constructor calls like Column(), Text(), Button() etc.
  //    Replace them with /*UI:Column*/ comments to keep the structure parseable.
  //    We do this globally with regex rather than AST-traversal because the
  //    DSL is not valid TS and would fail parsing.
  //
  //    Pattern: identifier followed by ( and optional content, possibly nested braces.
  //    We handle one level of nesting which covers most ArkTS UI DSL.
  const UI_COMPONENTS = [
    'Column', 'Row', 'Stack', 'Flex', 'Grid', 'List', 'ListItem',
    'Text', 'Button', 'Image', 'ImageAnimator', 'TextInput', 'TextArea',
    'Divider', 'Blank', 'Navigator', 'Tabs', 'TabContent', 'Swiper',
    'Progress', 'Slider', 'Toggle', 'Checkbox', 'Radio',
    'Scroll', 'Refresh', 'Marquee', 'QRCode', 'TextTimer',
    'Search', 'Span', 'Badge', 'Icon', 'AppBar',
    'Navigation', 'NavDestination', 'NavPathStack',
    'Menu', 'SubMenu', 'MenuItem',
    'AlertDialog', 'ActionSheet', 'Toast',
    'ForEach', 'LazyForEach',
  ];
  // Attribute methods (chained after UI components via .methodName())
  const UI_ATTRIBUTES = [
    'width', 'height', 'backgroundColor', 'fontSize', 'fontWeight',
    'margin', 'padding', 'alignItems', 'justifyContent', 'flexDirection',
    'onClick', 'onTouch', 'onAreaChange', 'onVisibleAreaChange',
    'borderRadius', 'border', 'shadow', 'opacity',
    'stateStyles', 'animation', 'transition',
    'layoutWeight', 'constraintSize', 'position',
    'rotate', 'scale', 'translate',
    'expandSafeArea', 'safeAreaPadding',
    'navigationBarHidden', 'navigation',
  ];

  // Replace top-level UI DSL calls with comment placeholders.
  // This regex matches: Identifier ( { ... } ) or Identifier ( ... );
  // We handle it iteratively to flatten nested DSL.
  let prev;
  let iterations = 0;
  do {
    prev = result;
    // Match UI component calls that contain nested braces
    result = result.replace(
      new RegExp(
        `(?:^|[\\s,;{}()])(?:this\\.)?(?:${UI_COMPONENTS.join('|')})\\s*\\(\\s*\\{([^{}]*(?:\\{[^{}]*\\}[^{}]*)*)\\}\\s*\\)`,
        'gm'
      ),
      (match, inner) => {
        // Preserve arrow functions and this references in the inner content
        const preserved = inner.replace(
          /=>[\s\S]*?(?:;|,|\}|\)|$)/g,
          (arrow) => {
            let r = `/*ARROW:${arrow.trim().slice(0, 60)}*/`;
            // Preserve original line count within arrow replacements
            const origNl = (arrow.match(/\n/g) || []).length;
            const newNl = (r.match(/\n/g) || []).length;
            if (origNl > newNl) r += '\n'.repeat(origNl - newNl);
            return r;
          }
        );
        let replacement = `/*UI_BLOCK*/${preserved}`;
        // Preserve original line count so TS parser line numbers match the original file
        const origNl = (match.match(/\n/g) || []).length;
        const newNl = (replacement.match(/\n/g) || []).length;
        if (origNl > newNl) replacement += '\n'.repeat(origNl - newNl);
        return replacement;
      }
    );
    iterations++;
  } while (result !== prev && iterations < 5);

  // 3) Clean up remaining bare UI calls (no nested braces, simpler)
  result = result.replace(
    new RegExp(
      `(${UI_COMPONENTS.join('|')})\\s*\\([^)]*\\)\\s*;?`,
      'g'
    ),
    (match, name) => {
      let replacement = `/*UI:${name}*/`;
      // Preserve original line count
      const origNl = (match.match(/\n/g) || []).length;
      const newNl = (replacement.match(/\n/g) || []).length;
      if (origNl > newNl) replacement += '\n'.repeat(origNl - newNl);
      return replacement;
    }
  );

  // 4) Handle chained method calls on UI components (e.g., .onClick(() => { this.xxx = ... }))
  //    These are actually fine for TS parser as long as they're in valid syntax.
  //    The replacement above may have broken some chains; clean up orphaned dots.
  result = result.replace(
    new RegExp(`\\n\\s*\\.(?:${UI_ATTRIBUTES.join('|')})\\s*\\(`, 'g'),
    '\n/*UI_CHAIN*/('
  );

  return result;
}

// ---------------------------------------------------------------------------
// Line number utilities
// ---------------------------------------------------------------------------

function getLineOfPosition(sourceFile, posOrNode) {
  let pos = typeof posOrNode === 'number' ? posOrNode : (posOrNode.pos ?? 0);
  if (pos < 0) pos = 0;
  return sourceFile.getLineAndCharacterOfPosition(pos).line + 1;
}

function getLineRange(sourceFile, node) {
  const startPos = node.getStart(sourceFile);
  const endPos = node.getEnd();
  return { lineStart: getLineOfPosition(sourceFile, startPos), lineEnd: getLineOfPosition(sourceFile, endPos) };
}

function getSnippet(source, line) {
  const lines = source.split('\n');
  return lines[line - 1]?.trim() ?? '';
}

// ---------------------------------------------------------------------------
// Decorator extraction
// ---------------------------------------------------------------------------

function extractDecorators(node) {
  const decorators = [];
  for (const dec of ts.getDecorators(node) ?? []) {
    if (ts.isCallExpression(dec.expression)) {
      decorators.push('@' + dec.expression.expression.getText());
    } else {
      decorators.push('@' + dec.expression.getText());
    }
  }
  return decorators;
}

// ---------------------------------------------------------------------------
// Main file analysis
// ---------------------------------------------------------------------------

function analyzeSourceFile(filePath, rawSource) {
  const source = preprocessArkTS(rawSource);
  const sourceFile = ts.createSourceFile(
    filePath, source, ts.ScriptTarget.Latest, /* setParentNodes */ true
  );

  const result = {
    filePath,
    classes: [],
  };

  // Visit top-level and nested declarations
  function visit(node) {
    // ---- Class declarations (including converted struct) ----
    if (ts.isClassDeclaration(node)) {
      const classInfo = analyzeClass(sourceFile, source, node);
      if (classInfo) result.classes.push(classInfo);
    }

    // ---- Interface declarations ----
    if (ts.isInterfaceDeclaration(node)) {
      const name = node.name.getText();
      const { lineStart, lineEnd } = getLineRange(sourceFile, node);
      const decorators = extractDecorators(node);
      result.classes.push({
        name, lineStart, lineEnd,
        extends: null,
        implements: [],
        decorators,
        isInterface: true,
        members: [],
        methods: [],
        assignments: [],
        newExpressions: [],
        eventRegistrations: [],
        timerCreations: [],
        arrowFunctions: [],
        imports: extractImports(sourceFile, source),
        exports: extractExports(sourceFile, source),
      });
    }

    ts.forEachChild(node, visit);
  }

  ts.forEachChild(sourceFile, visit);

  // Extract imports/exports at file level
  if (result.classes.length === 0) {
    result.classes.push({
      name: '(module-level)',
      lineStart: 1,
      lineEnd: getLineOfPosition(sourceFile, sourceFile.getEnd()),
      extends: null,
      implements: [],
      decorators: [],
      members: [],
      methods: [],
      assignments: extractFileLevelAssignments(sourceFile, source),
      newExpressions: extractFileLevelNewExpressions(sourceFile, source),
      eventRegistrations: extractFileLevelEvents(sourceFile, source),
      timerCreations: extractFileLevelTimers(sourceFile, source),
      arrowFunctions: extractFileLevelArrowFunctions(sourceFile, source),
      imports: extractImports(sourceFile, source),
      exports: extractExports(sourceFile, source),
    });
  } else {
    // Add file-level imports/exports to the first class
    const fileImports = extractImports(sourceFile, source);
    const fileExports = extractExports(sourceFile, source);
    if (fileImports.length > 0) result.classes[0].imports = fileImports;
    if (fileExports.length > 0) result.classes[0].exports = fileExports;

    // Also add file-level assignments/events/timers/arrowFunctions not inside any class
    const fileAssignments = extractFileLevelAssignments(sourceFile, source);
    const fileNewExprs = extractFileLevelNewExpressions(sourceFile, source);
    const fileEvents = extractFileLevelEvents(sourceFile, source);
    const fileTimers = extractFileLevelTimers(sourceFile, source);
    const fileArrows = extractFileLevelArrowFunctions(sourceFile, source);

    if (fileAssignments.length > 0 || fileNewExprs.length > 0 ||
        fileEvents.length > 0 || fileTimers.length > 0 || fileArrows.length > 0) {
      result.classes.push({
        name: '(module-level)',
        lineStart: 1,
        lineEnd: result.classes[result.classes.length - 1].lineEnd,
        extends: null,
        implements: [],
        decorators: [],
        members: [],
        methods: [],
        assignments: fileAssignments,
        newExpressions: fileNewExprs,
        eventRegistrations: fileEvents,
        timerCreations: fileTimers,
        arrowFunctions: fileArrows,
        imports: [],
        exports: [],
      });
    }
  }

  return result;
}

// ---------------------------------------------------------------------------
// Class analysis
// ---------------------------------------------------------------------------

function analyzeClass(sourceFile, source, node) {
  const name = node.name?.getText() ?? '(anonymous)';
  const { lineStart, lineEnd } = getLineRange(sourceFile, node);
  const decorators = extractDecorators(node);

  const extendsClause = node.heritageClauses?.find(
    c => c.token === ts.SyntaxKind.ExtendsKeyword
  )?.types[0]?.expression?.getText() ?? null;

  const implementsClause = node.heritageClauses
    ?.filter(c => c.token === ts.SyntaxKind.ImplementsKeyword)
    .flatMap(c => c.types.map(t => t.expression.getText())) ?? [];

  const members = [];
  const methods = [];
  const assignments = [];
  const newExpressions = [];
  const eventRegistrations = [];
  const timerCreations = [];
  const arrowFunctions = [];

  for (const member of node.members) {
    // Property declarations (member variables)
    if (ts.isPropertyDeclaration(member)) {
      members.push({
        name: member.name.getText(),
        type: member.type?.getText() ?? null,
        decorators: extractDecorators(member),
        line: getLineOfPosition(sourceFile, member),
        isStatic: member.modifiers?.some(m => m.kind === ts.SyntaxKind.StaticKeyword) ?? false,
      });
    }

    // Method declarations
    if (ts.isMethodDeclaration(member)) {
      const methodName = member.name.getText();
      const params = member.parameters.map(p => p.name.getText());
      const isAsync = member.modifiers?.some(m => m.kind === ts.SyntaxKind.AsyncKeyword) ?? false;
      const { lineStart: mlStart, lineEnd: mlEnd } = getLineRange(sourceFile, member);

      let hasThisCapture = false;
      let localArrows = [];
      let localAssignments = [];
      let localNewExprs = [];
      let localEvents = [];
      let localTimers = [];

      // Walk method body
      if (member.body) {
        function visitBody(n) {
          if (ts.isArrowFunction(n) || ts.isFunctionExpression(n)) {
            const capturesThis = checkCapturesThis(n);
            const line = getLineOfPosition(sourceFile, n);
            const snippet = getSnippet(source, line);
            if (capturesThis) hasThisCapture = true;
            localArrows.push({ line, capturesThis, codeSnippet: snippet });

            // Check arrow body for events, timers, etc.
            if (n.body) {
              ts.forEachChild(n.body, visitBody);
            }
          }
          if (ts.isCallExpression(n)) {
            const evt = extractEventRegistration(sourceFile, source, n);
            if (evt) localEvents.push(evt);
            const timer = extractTimerCreation(sourceFile, source, n);
            if (timer) localTimers.push(timer);
          }
          if (ts.isNewExpression(n)) {
            const typeName = n.expression.getText();
            const line = getLineOfPosition(sourceFile, n);
            localNewExprs.push({ typeName, line, codeSnippet: getSnippet(source, line) });
          }
          if (ts.isBinaryExpression(n) && n.operatorToken.kind === ts.SyntaxKind.EqualsToken) {
            const left = n.left.getText();
            if (left.startsWith('this.')) {
              const line = getLineOfPosition(sourceFile, n);
              localAssignments.push({ target: left, line, codeSnippet: getSnippet(source, line) });
            }
          }
          ts.forEachChild(n, visitBody);
        }
        ts.forEachChild(member.body, visitBody);
      }

      // 提取方法调用（用于构建调用图）
      const methodCalls = [];
      function extractCalls(n) {
        if (ts.isCallExpression(n)) {
          const expr = n.expression;
          let calleeName = null;
          let calleeTarget = null;

          if (ts.isIdentifier(expr)) {
            calleeName = expr.getText();
          } else if (ts.isPropertyAccessExpression(expr)) {
            calleeTarget = expr.expression.getText();
            calleeName = expr.name.getText();
          }

          if (calleeName) {
            methodCalls.push({
              callee: calleeTarget ? `${calleeTarget}.${calleeName}` : calleeName,
              line: getLineOfPosition(sourceFile, n),
              codeSnippet: getSnippet(source, getLineOfPosition(sourceFile, n)),
            });
          }
        }
        ts.forEachChild(n, extractCalls);
      }
      if (member.body) extractCalls(member.body);

      methods.push({
        name: methodName,
        params,
        isAsync,
        lineStart: mlStart,
        lineEnd: mlEnd,
        hasThisCapture,
        methodCalls,
      });

      arrowFunctions.push(...localArrows);
      assignments.push(...localAssignments);
      newExpressions.push(...localNewExprs);
      eventRegistrations.push(...localEvents);
      timerCreations.push(...localTimers);
    }
  }

  return {
    name,
    lineStart,
    lineEnd,
    extends: extendsClause,
    implements: implementsClause,
    decorators,
    members,
    methods,
    assignments,
    newExpressions,
    eventRegistrations,
    timerCreations,
    arrowFunctions,
    imports: [],     // filled at file level
    exports: [],     // filled at file level
  };
}

// ---------------------------------------------------------------------------
// Pattern extraction helpers (regex-based on source for file-level items)
// ---------------------------------------------------------------------------

function extractImports(sourceFile, source) {
  const imports = [];
  const re = /^import\s+(?:type\s+)?(?:(\{[^}]*\})|(\w+)(?:\s*,\s*\{[^}]*\})?|(\*))\s+from\s+['"]([^'"]+)['"]/gm;
  let m;
  while ((m = re.exec(source)) !== null) {
    const named = m[1] ? m[1].slice(1, -1).split(',').map(s => s.trim().split(/\s+as\s+/)[0].split(/\s+type\s+/).pop()).filter(Boolean) : [];
    const default_ = m[2] ? [m[2]] : [];
    const all = m[3] ? ['*'] : [];
    const modulePath = m[4];
    const line = source.substring(0, m.index).split('\n').length;
    imports.push({ importedNames: [...all, ...default_, ...named], modulePath, line });
  }
  return imports;
}

function extractExports(sourceFile, source) {
  const exports = [];
  const re = /^export\s+(?:(default)\s+)?(?:const|let|function|class|interface|type|enum)\s+(\w+)/gm;
  let m;
  while ((m = re.exec(source)) !== null) {
    const kind = m[1] ? 'default' : 'named';
    const name = m[2];
    const line = source.substring(0, m.index).split('\n').length;
    exports.push({ names: [name], kind, line });
  }
  return exports;
}

function extractFileLevelAssignments(sourceFile, source) {
  const results = [];
  const re = /^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=/gm;
  let m;
  while ((m = re.exec(source)) !== null) {
    const line = source.substring(0, m.index).split('\n').length;
    results.push({ target: m[1], line, codeSnippet: getSnippet(source, line) });
  }
  return results;
}

function extractFileLevelNewExpressions(sourceFile, source) {
  const results = [];
  // Only match new expressions in module-level const/let/var assignments
  // (class-level ones are already extracted via AST)
  const re = /^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*new\s+(\w+)/gm;
  let m;
  while ((m = re.exec(source)) !== null) {
    const line = source.substring(0, m.index).split('\n').length;
    results.push({ typeName: m[2], line, codeSnippet: getSnippet(source, line) });
  }
  return results;
}

function extractFileLevelEvents(sourceFile, source) {
  const results = [];
  const re = /((?:eventHub|Emitter|AppEventManager|EventHub)\s*\.\s*)(on|off|once|emit)\s*\(\s*['"]?([^'"),\s]+)/g;
  let m;
  while ((m = re.exec(source)) !== null) {
    const line = source.substring(0, m.index).split('\n').length;
    results.push({
      method: m[2],
      target: m[1].trim().split('.')[0],
      eventName: m[3],
      line,
      codeSnippet: getSnippet(source, line),
    });
  }
  return results;
}

function extractFileLevelTimers(sourceFile, source) {
  const results = [];
  const re = /(setInterval|setTimeout|clearInterval|clearTimeout)\s*\(/g;
  let m;
  while ((m = re.exec(source)) !== null) {
    const line = source.substring(0, m.index).split('\n').length;
    results.push({ kind: m[1], line, codeSnippet: getSnippet(source, line) });
  }
  return results;
}

function extractFileLevelArrowFunctions(sourceFile, source) {
  const results = [];
  // Only match top-level arrow function assignments: const/let/var name = (...) =>
  // (arrow functions inside class methods are already extracted via AST)
  const re = /^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:\([^)]*\)|[a-zA-Z_$][\w$]*)\s*=>/gm;
  let m;
  while ((m = re.exec(source)) !== null) {
    const line = source.substring(0, m.index).split('\n').length;
    const snippet = getSnippet(source, line);
    const capturesThis = /\bthis\b/.test(m[0]);
    results.push({ line, capturesThis, codeSnippet: snippet, parentMethod: null });
  }
  return results;
}

function extractEventRegistration(sourceFile, source, callNode) {
  const expr = callNode.expression;
  if (!ts.isPropertyAccessExpression(expr)) return null;
  const methodName = expr.name.getText();
  if (!['on', 'off', 'once', 'emit'].includes(methodName)) return null;
  const target = expr.expression.getText();
  if (!['eventHub', 'Emitter', 'AppEventManager', 'EventHub'].includes(target)) return null;
  const line = getLineOfPosition(sourceFile, callNode);
  let eventName = null;
  if (callNode.arguments.length > 0) {
    const arg = callNode.arguments[0];
    if (ts.isStringLiteral(arg)) eventName = arg.text;
    else eventName = arg.getText();
  }
  return { method: methodName, target, eventName, line, codeSnippet: getSnippet(source, line) };
}

function extractTimerCreation(sourceFile, source, callNode) {
  const expr = callNode.expression;
  const name = ts.isIdentifier(expr) ? expr.getText() :
               ts.isPropertyAccessExpression(expr) ? expr.name.getText() : null;
  if (!['setInterval', 'setTimeout', 'clearInterval', 'clearTimeout'].includes(name)) return null;
  const line = getLineOfPosition(sourceFile, callNode);
  return { kind: name, line, codeSnippet: getSnippet(source, line) };
}

function checkCapturesThis(arrowNode) {
  let captures = false;
  function visit(n) {
    if (n.kind === ts.SyntaxKind.ThisKeyword) { captures = true; return; }
    ts.forEachChild(n, visit);
  }
  if (arrowNode.body) ts.forEachChild(arrowNode.body, visit);
  return captures;
}

// ---------------------------------------------------------------------------
// Decorator graph (cross-file @Provide/@Consume, @Link)
// ---------------------------------------------------------------------------

function buildDecoratorGraph(allFiles) {
  const graph = [];
  for (const file of allFiles) {
    for (const cls of file.classes) {
      for (const member of cls.members) {
        const hasProvide = member.decorators.includes('@Provide');
        const hasLink = member.decorators.includes('@Link');
        if (hasProvide) {
          graph.push({
            type: '@Provide/@Consume',
            provider: { file: file.filePath, component: cls.name, fieldName: member.name },
            consumer: { file: '(unknown)', component: '(consumed by descendants)', fieldName: member.name },
          });
        }
        if (hasLink) {
          graph.push({
            type: '@Link',
            provider: { file: '(unknown)', component: '(parent)', fieldName: member.name },
            consumer: { file: file.filePath, component: cls.name, fieldName: member.name },
          });
        }
      }
    }
  }
  return graph;
}

// ---------------------------------------------------------------------------
// Import graph
// ---------------------------------------------------------------------------

function buildImportGraph(allFiles) {
  const edges = [];
  for (const file of allFiles) {
    for (const cls of file.classes) {
      for (const imp of (cls.imports || [])) {
        edges.push({ from: file.filePath, to: imp.modulePath, names: imp.importedNames });
      }
    }
  }
  return edges;
}

// ---------------------------------------------------------------------------
// Call graph (cross-file method call relationships)
// ---------------------------------------------------------------------------

function buildCallGraph(allFiles) {
  const edges = [];
  // Build method name -> file/class index
  const methodIndex = new Map();
  for (const file of allFiles) {
    for (const cls of file.classes) {
      for (const method of cls.methods) {
        methodIndex.set(method.name, { file: file.filePath, className: cls.name });
      }
    }
  }
  // Match call relationships
  for (const file of allFiles) {
    for (const cls of file.classes) {
      for (const method of cls.methods) {
        for (const call of (method.methodCalls || [])) {
          const calleeBase = call.callee.includes('.') ? call.callee.split('.')[1] : call.callee;
          const resolved = methodIndex.get(calleeBase) || methodIndex.get(call.callee);
          if (resolved) {
            edges.push({
              from: { file: file.filePath, className: cls.name, methodName: method.name },
              to: { file: resolved.file, className: resolved.className, methodName: calleeBase },
            });
          }
        }
      }
    }
  }
  return edges;
}

// ---------------------------------------------------------------------------
// Main entry point
// ---------------------------------------------------------------------------

(async () => {
  const allFiles = [];

  for (const filePath of files) {
    if (!existsSync(filePath)) {
      console.error(JSON.stringify({ error: `File not found: ${filePath}` }));
      process.exit(1);
    }

    try {
      const rawSource = readFileSync(filePath, 'utf-8');
      const analysis = analyzeSourceFile(filePath, rawSource);
      allFiles.push(analysis);
    } catch (err) {
      console.error(JSON.stringify({ error: `Failed to parse ${filePath}: ${err.message}` }));
      process.exit(1);
    }
  }

  const output = {
    version: '1.0.0',
    files: allFiles,
    crossFile: {
      importGraph: buildImportGraph(allFiles),
      callGraph: buildCallGraph(allFiles),
      decoratorGraph: buildDecoratorGraph(allFiles),
    },
  };

  const json = JSON.stringify(output, null, 2);

  if (outputPath) {
    writeFileSync(resolve(outputPath), json, 'utf-8');
    console.error(`Parsed ${files.length} file(s) → ${resolve(outputPath)}`);
  } else {
    process.stdout.write(json);
  }
})();
