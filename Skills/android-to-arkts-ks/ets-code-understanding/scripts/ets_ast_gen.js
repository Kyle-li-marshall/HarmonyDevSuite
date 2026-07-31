#!/usr/bin/env node

'use strict';

const fs = require('fs');
const path = require('path');

const args = parseArgs(process.argv.slice(2));

if (args.help) {
  printUsage();
  process.exit(0);
}

const entryPath = args.entry;
const projectRoot = args['project-root'] || inferProjectRoot(entryPath);
const outputDir = args['output-dir'];
const sdkTsPath = args['sdk-ts'] || findDefaultSdkTs();
const maxDepth = args['max-depth'] ? parseInt(args['max-depth'], 10) : null;
const compact = args.compact || false;

if (!entryPath || !outputDir) {
  console.error('Error: --entry and --output-dir are required.');
  printUsage();
  process.exit(1);
}

if (!fs.existsSync(entryPath)) {
  console.error(`Error: Entry path not found: ${entryPath}`);
  process.exit(1);
}

if (!sdkTsPath || !fs.existsSync(path.join(sdkTsPath, 'lib', 'typescript.js'))) {
  console.error('Error: ohos-typescript not found. Please install DevEco Studio or specify --sdk-ts path.');
  console.error('Expected path: <sdk-ts>/lib/typescript.js');
  process.exit(1);
}

const ts = require(path.join(sdkTsPath, 'lib', 'typescript.js'));
const SCRIPT_KIND_ETS = 8;

const resolvedEntry = path.resolve(entryPath);
const resolvedRoot = path.resolve(projectRoot);
const resolvedOutput = path.resolve(outputDir);

fs.mkdirSync(resolvedOutput, { recursive: true });

const etsFiles = collectEtsFiles(resolvedEntry);
console.log(`Found ${etsFiles.length} .ets/.ts file(s) to parse`);

const summary = {
  projectRoot: resolvedRoot,
  inputPath: resolvedEntry,
  totalFiles: etsFiles.length,
  totalNodes: 0,
  files: [],
};

for (const filePath of etsFiles) {
  const startTime = Date.now();
  const sourceText = fs.readFileSync(filePath, 'utf-8');
  const ext = path.extname(filePath);
  const scriptKind = (ext === '.ets') ? SCRIPT_KIND_ETS : ts.ScriptKind.TS;

  const sourceFile = ts.createSourceFile(
    filePath,
    sourceText,
    ts.ScriptTarget.ES2021,
    true,
    scriptKind
  );

  const nodeCount = countNodes(sourceFile);
  const ast = serializeNode(sourceFile, 0, sourceFile);

  const fileName = path.basename(filePath, ext);
  const outputPath = path.join(resolvedOutput, `${fileName}_ast.json`);

  const result = {
    sourceFile: filePath,
    parseTime: new Date().toISOString(),
    nodeCount,
    ast,
  };

  writeJsonOutput(outputPath, result);
  const elapsed = Date.now() - startTime;

  summary.totalNodes += nodeCount;
  summary.files.push({
    filePath,
    outputPath,
    nodeCount,
    parseTime: result.parseTime,
    elapsedMs: elapsed,
  });

  console.log(`  ${path.basename(filePath)} → ${nodeCount} nodes (${elapsed}ms)`);
}

if (etsFiles.length > 1) {
  writeJsonOutput(path.join(resolvedOutput, 'ast_summary.json'), summary);
}

console.log(`\n=== AST Generation Complete ===`);
console.log(`Files: ${etsFiles.length}`);
console.log(`Total nodes: ${summary.totalNodes}`);
console.log(`Output dir: ${resolvedOutput}`);

function collectEtsFiles(entryPath) {
  if (fs.statSync(entryPath).isFile()) {
    return [entryPath];
  }
  const files = [];
  walkDir(entryPath, files);
  return files.sort();
}

function walkDir(dir, files) {
  for (const entry of fs.readdirSync(dir)) {
    const fullPath = path.join(dir, entry);
    const stat = fs.statSync(fullPath);
    if (stat.isDirectory()) {
      if (entry !== 'oh_modules' && entry !== 'node_modules' && entry !== '.ai_coding') {
        walkDir(fullPath, files);
      }
    } else if (stat.isFile() && (fullPath.endsWith('.ets') || fullPath.endsWith('.ts'))) {
      files.push(fullPath);
    }
  }
}

function serializeNode(node, depth, sourceFileRef) {
  if (maxDepth !== null && depth > maxDepth) {
    return { kind: getNodeKindName(node), kindId: node.kind, text: truncate(getNodeText(node), 200), _truncated: true };
  }

  const result = {
    kind: getNodeKindName(node),
    kindId: node.kind,
  };

  const nodeText = getNodeText(node);
  if (nodeText) {
    result.text = nodeText;
  }

  if (!compact) {
    if (node.pos !== undefined) result.pos = node.pos;
    if (node.end !== undefined) result.end = node.end;

    if (sourceFileRef && node.pos >= 0) {
      const lineAndChar = ts.getLineAndCharacterOfPosition(sourceFileRef, node.pos);
      if (lineAndChar) {
        result.line = lineAndChar.line + 1;
        result.character = lineAndChar.character + 1;
      }
    }
  }

  const decorators = getDecoratorNames(node);
  if (decorators.length > 0) {
    result.decorators = decorators;
  }

  const children = getSerializableChildren(node, depth, sourceFileRef);
  if (children.length > 0) {
    result.children = children;
  }

  return result;
}

function getSerializableChildren(node, parentDepth, sourceFileRef) {
  const children = [];
  const childDepth = parentDepth + 1;

  ts.forEachChild(node, (child) => {
    children.push(serializeNode(child, childDepth, sourceFileRef));
  });

  return children;
}

function getNodeKindName(node) {
  const kindName = ts.SyntaxKind[node.kind];
  if (kindName) return kindName;

  if (node.kind === 200) return 'StructDeclaration';
  if (node.kind === 220) return 'EtsComponentExpression';
  if (node.kind === 221) return 'EtsComponentCreate';

  return `Unknown_${node.kind}`;
}

function getNodeText(node) {
  if (ts.isIdentifier(node)) return node.text;
  if (ts.isStringLiteral(node)) return node.text;
  if (ts.isNumericLiteral(node)) return node.text;
  if (node.kind === ts.SyntaxKind.ThisKeyword) return 'this';
  if (node.kind === ts.SyntaxKind.TrueKeyword) return 'true';
  if (node.kind === ts.SyntaxKind.FalseKeyword) return 'false';
  if (node.kind === ts.SyntaxKind.NullKeyword) return 'null';
  if (node.kind === ts.SyntaxKind.ExportKeyword) return 'export';
  if (node.kind === ts.SyntaxKind.ImportKeyword) return 'import';
  if (node.kind === ts.SyntaxKind.DefaultKeyword) return 'default';
  if (node.kind === ts.SyntaxKind.PublicKeyword) return 'public';
  if (node.kind === ts.SyntaxKind.PrivateKeyword) return 'private';
  if (node.kind === ts.SyntaxKind.ProtectedKeyword) return 'protected';
  if (node.kind === ts.SyntaxKind.StaticKeyword) return 'static';
  if (node.kind === ts.SyntaxKind.ReadOnlyKeyword) return 'readonly';
  if (node.kind === ts.SyntaxKind.ConstKeyword) return 'const';
  if (node.kind === ts.SyntaxKind.LetKeyword) return 'let';
  if (node.kind === ts.SyntaxKind.VarKeyword) return 'var';
  if (node.kind === ts.SyntaxKind.AsyncKeyword) return 'async';
  if (node.kind === ts.SyntaxKind.AwaitKeyword) return 'await';
  if (node.kind === ts.SyntaxKind.NewKeyword) return 'new';
  if (node.kind === ts.SyntaxKind.ReturnKeyword) return 'return';
  if (node.kind === ts.SyntaxKind.IfKeyword) return 'if';
  if (node.kind === ts.SyntaxKind.ElseKeyword) return 'else';
  if (node.kind === ts.SyntaxKind.ForKeyword) return 'for';
  if (node.kind === ts.SyntaxKind.WhileKeyword) return 'while';
  if (node.kind === ts.SyntaxKind.DoKeyword) return 'do';
  if (node.kind === ts.SyntaxKind.SwitchKeyword) return 'switch';
  if (node.kind === ts.SyntaxKind.CaseKeyword) return 'case';
  if (node.kind === ts.SyntaxKind.BreakKeyword) return 'break';
  if (node.kind === ts.SyntaxKind.ContinueKeyword) return 'continue';
  if (node.kind === ts.SyntaxKind.ThrowKeyword) return 'throw';
  if (node.kind === ts.SyntaxKind.TryKeyword) return 'try';
  if (node.kind === ts.SyntaxKind.CatchKeyword) return 'catch';
  if (node.kind === ts.SyntaxKind.FinallyKeyword) return 'finally';
  if (node.kind === ts.SyntaxKind.TypeOfKeyword) return 'typeof';
  if (node.kind === ts.SyntaxKind.InstanceOfKeyword) return 'instanceof';
  if (node.kind === ts.SyntaxKind.InKeyword) return 'in';
  if (node.kind === ts.SyntaxKind.FromKeyword) return 'from';
  if (node.kind === ts.SyntaxKind.OfKeyword) return 'of';
  if (node.kind === ts.SyntaxKind.AsKeyword) return 'as';
  if (node.kind === ts.SyntaxKind.ExtendsKeyword) return 'extends';
  if (node.kind === ts.SyntaxKind.ImplementsKeyword) return 'implements';
  if (node.kind === ts.SyntaxKind.AbstractKeyword) return 'abstract';
  if (node.kind === ts.SyntaxKind.OverrideKeyword) return 'override';
  if (node.kind === ts.SyntaxKind.EnumKeyword) return 'enum';
  if (node.kind === ts.SyntaxKind.TypeKeyword) return 'type';
  if (node.kind === ts.SyntaxKind.InterfaceKeyword) return 'interface';
  if (node.kind === ts.SyntaxKind.ClassKeyword) return 'class';
  if (node.kind === ts.SyntaxKind.FunctionKeyword) return 'function';
  if (node.kind === ts.SyntaxKind.VoidKeyword) return 'void';
  if (node.kind === ts.SyntaxKind.NumberKeyword) return 'number';
  if (node.kind === ts.SyntaxKind.StringKeyword) return 'string';
  if (node.kind === ts.SyntaxKind.BooleanKeyword) return 'boolean';
  if (node.kind === ts.SyntaxKind.ObjectKeyword) return 'object';
  if (node.kind === ts.SyntaxKind.AnyKeyword) return 'any';
  if (node.kind === ts.SyntaxKind.UnknownKeyword) return 'unknown';
  if (node.kind === ts.SyntaxKind.NeverKeyword) return 'never';
  if (node.kind === ts.SyntaxKind.UndefinedKeyword) return 'undefined';
  if (node.kind === ts.SyntaxKind.SymbolKeyword) return 'symbol';
  if (node.kind === ts.SyntaxKind.DeleteKeyword) return 'delete';
  if (node.kind === ts.SyntaxKind.DebuggerKeyword) return 'debugger';
  if (node.kind === ts.SyntaxKind.SuperKeyword) return 'super';
  if (node.kind === ts.SyntaxKind.YieldKeyword) return 'yield';
  if (node.kind === ts.SyntaxKind.WithKeyword) return 'with';

  if (node.kind === ts.SyntaxKind.SourceFile) {
    return node.fileName || '';
  }

  if (ts.isStructDeclaration && ts.isStructDeclaration(node) && node.name) {
    return node.name.text;
  }
  if (ts.isClassDeclaration(node) && node.name) {
    return node.name.text;
  }
  if (ts.isInterfaceDeclaration(node) && node.name) {
    return node.name.text;
  }
  if (ts.isEnumDeclaration(node) && node.name) {
    return node.name.text;
  }
  if (ts.isMethodDeclaration(node) && node.name) {
    return ts.isIdentifier(node.name) ? node.name.text : node.name.getText();
  }
  if (ts.isPropertyDeclaration(node) && node.name) {
    return ts.isIdentifier(node.name) ? node.name.text : node.name.getText();
  }
  if (ts.isFunctionDeclaration(node) && node.name) {
    return node.name.text;
  }
  if (ts.isVariableDeclaration(node) && node.name) {
    return ts.isIdentifier(node.name) ? node.name.text : '';
  }
  if (ts.isImportDeclaration(node) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
    return node.moduleSpecifier.text;
  }
  if (ts.isExportDeclaration(node)) {
    return '';
  }
  if (ts.isCallExpression(node) && node.expression) {
    if (ts.isIdentifier(node.expression)) return node.expression.text;
    if (ts.isPropertyAccessExpression(node.expression)) return node.expression.getText();
    return '';
  }
  if (ts.isPropertyAccessExpression(node)) {
    return node.getText ? node.getText() : '';
  }
  if (ts.isElementAccessExpression(node)) {
    return '';
  }
  if (ts.isObjectLiteralExpression(node)) {
    return '';
  }
  if (ts.isArrayLiteralExpression(node)) {
    return '';
  }
  if (ts.isBlock(node)) {
    return '';
  }
  if (ts.isParenthesizedExpression(node)) {
    return '';
  }
  if (ts.isBinaryExpression(node)) {
    return '';
  }
  if (ts.isConditionalExpression(node)) {
    return '';
  }
  if (ts.isPrefixUnaryExpression(node)) {
    return '';
  }
  if (ts.isPostfixUnaryExpression(node)) {
    return '';
  }
  if (ts.isAssignmentExpression(node)) {
    return '';
  }
  if (ts.isReturnStatement(node)) {
    return '';
  }
  if (ts.isExpressionStatement(node)) {
    return '';
  }
  if (ts.isIfStatement(node)) {
    return '';
  }
  if (ts.isForStatement(node)) {
    return '';
  }
  if (ts.isForInStatement(node)) {
    return '';
  }
  if (ts.isForOfStatement(node)) {
    return '';
  }
  if (ts.isWhileStatement(node)) {
    return '';
  }
  if (ts.isDoStatement(node)) {
    return '';
  }
  if (ts.isSwitchStatement(node)) {
    return '';
  }
  if (ts.isCaseClause(node)) {
    return '';
  }
  if (ts.isDefaultClause(node)) {
    return '';
  }
  if (ts.isTryStatement(node)) {
    return '';
  }
  if (ts.isCatchClause(node)) {
    return '';
  }
  if (ts.isThrowStatement(node)) {
    return '';
  }
  if (ts.isNewExpression(node) && node.expression) {
    return ts.isIdentifier(node.expression) ? node.expression.text : '';
  }
  if (ts.isTypeReferenceNode && ts.isTypeReferenceNode(node) && node.typeName) {
    return ts.isIdentifier(node.typeName) ? node.typeName.text : node.typeName.getText();
  }
  if (ts.isArrayTypeNode && ts.isArrayTypeNode(node)) {
    return '';
  }
  if (ts.isUnionTypeNode && ts.isUnionTypeNode(node)) {
    return '';
  }
  if (ts.isIntersectionTypeNode && ts.isIntersectionTypeNode(node)) {
    return '';
  }
  if (ts.isLiteralTypeNode && ts.isLiteralTypeNode(node)) {
    return '';
  }
  if (ts.isTypeLiteralNode && ts.isTypeLiteralNode(node)) {
    return '';
  }
  if (ts.isParenthesizedTypeNode && ts.isParenthesizedTypeNode(node)) {
    return '';
  }
  if (ts.isTypeOperatorNode && ts.isTypeOperatorNode(node)) {
    return '';
  }
  if (ts.isIndexedAccessTypeNode && ts.isIndexedAccessTypeNode(node)) {
    return '';
  }
  if (ts.isParameter(node) && node.name) {
    return ts.isIdentifier(node.name) ? node.name.text : '';
  }
  if (ts.isDecorator(node)) {
    if (ts.isIdentifier(node.expression)) return node.expression.text;
    if (ts.isCallExpression(node.expression) && ts.isIdentifier(node.expression.expression)) {
      return node.expression.expression.text;
    }
    return '';
  }
  if (ts.isTemplateExpression(node)) {
    return '';
  }
  if (ts.isTaggedTemplateExpression(node)) {
    return '';
  }
  if (ts.isSpreadAssignment(node)) {
    return '';
  }
  if (ts.isSpreadElement(node)) {
    return '';
  }
  if (ts.isBindingElement(node) && node.name) {
    return ts.isIdentifier(node.name) ? node.name.text : '';
  }
  if (ts.isImportSpecifier(node) && node.name) {
    return node.name.text;
  }
  if (ts.isExportSpecifier(node) && node.name) {
    return node.name.text;
  }
  if (ts.isNamedImports(node)) {
    return '';
  }
  if (ts.isNamespaceImport(node) && node.name) {
    return node.name.text;
  }
  if (ts.isImportClause(node)) {
    return '';
  }
  if (ts.isModuleDeclaration(node) && node.name) {
    return node.name.getText();
  }

  if (node.kind === 220) {
    if (node.expression) {
      if (ts.isIdentifier(node.expression)) return node.expression.text;
      if (ts.isPropertyAccessExpression(node.expression) && ts.isIdentifier(node.expression.name)) {
        return node.expression.name.text;
      }
    }
    return '';
  }

  if (node.kind === 221) return '';

  return '';
}

function getDecoratorNames(node) {
  const names = [];
  const decorators = ts.getAllDecorators ? ts.getAllDecorators(node) : (node.decorators || []);
  if (!decorators) return names;

  for (const d of decorators) {
    const expr = d.expression;
    if (ts.isIdentifier(expr)) {
      names.push(expr.text);
    } else if (ts.isCallExpression(expr) && ts.isIdentifier(expr.expression)) {
      names.push(expr.expression.text);
    }
  }
  return names;
}

function countNodes(node) {
  let count = 1;
  ts.forEachChild(node, (child) => {
    count += countNodes(child);
  });
  return count;
}

function truncate(str, maxLen) {
  if (!str || str.length <= maxLen) return str;
  return str.substring(0, maxLen) + '...';
}

function inferProjectRoot(entryPath) {
  const resolved = path.resolve(entryPath);
  let dir = fs.statSync(resolved).isFile() ? path.dirname(resolved) : resolved;

  while (dir.length > 1) {
    if (fs.existsSync(path.join(dir, 'oh-package.json5')) || fs.existsSync(path.join(dir, 'build-profile.json5'))) {
      return dir;
    }
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return dir;
}

function findDefaultSdkTs() {
  const defaultPaths = [
    '/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/ets/build-tools/ets-loader/node_modules/typescript',
    path.join(process.env.HOME || '', 'DevEcoStudio/sdk/default/openharmony/ets/build-tools/ets-loader/node_modules/typescript'),
  ];

  for (const p of defaultPaths) {
    if (fs.existsSync(path.join(p, 'lib', 'typescript.js'))) {
      return p;
    }
  }
  return null;
}

function writeJsonOutput(filePath, data) {
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2), 'utf-8');
}

function parseArgs(argv) {
  const result = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) {
      const key = argv[i].slice(2);
      if (i + 1 < argv.length && !argv[i + 1].startsWith('--')) {
        result[key] = argv[i + 1];
        i++;
      } else {
        result[key] = true;
      }
    }
  }
  return result;
}

function printUsage() {
  console.log(`
Usage: node ets_ast_gen.js [options]

Options:
  --entry <path>          Entry .ets file or directory containing .ets files
  --project-root <path>   Project root directory (default: auto-detect from entry)
  --output-dir <path>     Output directory for AST JSON files
  --sdk-ts <path>         Path to ohos-typescript (default: auto-detect from DevEco Studio)
  --max-depth <N>         Max AST tree depth (default: unlimited)
  --compact               Compact mode: only kind + text + children, omit pos/end/line info
  --help                  Show this help message

Examples:
  # Single file
  node ets_ast_gen.js \
    --entry /path/to/project/entry/src/main/ets/pages/Index.ets \
    --project-root /path/to/project \
    --output-dir /path/to/project/.ai_coding/ets-code-understanding

  # Directory (all .ets files)
  node ets_ast_gen.js \
    --entry /path/to/project/entry/src/main/ets \
    --project-root /path/to/project \
    --output-dir /path/to/project/.ai_coding/ets-code-understanding

  # Compact + max depth
  node ets_ast_gen.js \
    --entry /path/to/pages/Index.ets \
    --project-root /path/to/project \
    --output-dir /path/to/output \
    --compact --max-depth 5
`);
}