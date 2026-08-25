#!/usr/bin/env node
/**
 * Install Skill packages from node_modules/ into .skills/.
 *
 * Scans node_modules/ for packages whose name starts with "harmony-skills-"
 * (including scoped packages like @scope/harmony-skills-*), reads each
 * package's "files" array, and copies the declared skill directories verbatim
 * into .skills/.
 *
 * This script only overwrites the specific directories declared in each
 * package's "files" field. It does NOT wipe .skills/ — directories created
 * by other means (e.g. SkillManager.pull_skill for Matrix platform skills)
 * are preserved.
 *
 * Security: each "files" entry is validated to ensure the resolved source
 * path stays within the package directory and the resolved destination
 * path stays within .skills/, preventing path-traversal attacks from
 * malicious npm packages.
 *
 * Usage:
 *   node scripts/install_skills.js
 */
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ROOT = path.resolve(__dirname, '..');
const NODE_MODULES = path.join(ROOT, 'node_modules');
const SKILLS_DIR = path.join(ROOT, '.skills');
const INSTALL_STATE_FILE = path.join(SKILLS_DIR, '.install-state.json');
const INSTALL_STATE_VERSION = 1;
const DEPENDENCY_FILES = ['package.json', 'package-lock.json'];
const PREFIX = 'harmony-skills-';

function dependencyFingerprint() {
  const files = {};
  for (const name of DEPENDENCY_FILES) {
    const file = path.join(ROOT, name);
    files[name] = fs.existsSync(file)
      ? crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')
      : null;
  }
  return { version: INSTALL_STATE_VERSION, files };
}

function installStateIsCurrent() {
  if (!fs.existsSync(NODE_MODULES) || !fs.existsSync(SKILLS_DIR)
      || !fs.existsSync(INSTALL_STATE_FILE)) {
    return false;
  }
  try {
    const state = JSON.parse(fs.readFileSync(INSTALL_STATE_FILE, 'utf-8'));
    return JSON.stringify(state.fingerprint) === JSON.stringify(dependencyFingerprint());
  } catch {
    return false;
  }
}

function writeInstallState(total) {
  const state = {
    fingerprint: dependencyFingerprint(),
    installedSkillDirectories: total,
  };
  fs.writeFileSync(INSTALL_STATE_FILE, `${JSON.stringify(state, null, 2)}\n`);
}

/**
 * Verify that *resolved* stays within *base* directory.
 * Returns true if safe, false otherwise.
 */
function isWithin(resolved, base) {
  const rel = path.relative(base, resolved);
  return rel !== '' && !rel.startsWith('..') && !path.isAbsolute(rel);
}

function findSkillPackages() {
  if (!fs.existsSync(NODE_MODULES)) {
    console.error('ERROR: node_modules/ not found. Run "npm install" first.');
    process.exit(1);
  }
  const packages = [];
  // Top-level packages (including symlinks from file: dependencies)
  for (const entry of fs.readdirSync(NODE_MODULES, { withFileTypes: true })) {
    if ((entry.isDirectory() || entry.isSymbolicLink()) && entry.name.startsWith(PREFIX)) {
      packages.push({ name: entry.name, path: path.join(NODE_MODULES, entry.name) });
    }
  }
  // Scoped packages: @scope/harmony-skills-*
  for (const entry of fs.readdirSync(NODE_MODULES, { withFileTypes: true })) {
    if ((entry.isDirectory() || entry.isSymbolicLink()) && entry.name.startsWith('@')) {
      const scopeDir = path.join(NODE_MODULES, entry.name);
      for (const sub of fs.readdirSync(scopeDir, { withFileTypes: true })) {
        if (sub.isDirectory() && sub.name.startsWith(PREFIX)) {
          packages.push({
            name: `${entry.name}/${sub.name}`,
            path: path.join(scopeDir, sub.name),
          });
        }
      }
    }
  }
  return packages;
}

function installPackage(pkgPath, pkgName) {
  const pjPath = path.join(pkgPath, 'package.json');
  if (!fs.existsSync(pjPath)) {
    console.warn(`WARN: ${pkgName} has no package.json, skipping.`);
    return 0;
  }
  let files;
  try {
    files = JSON.parse(fs.readFileSync(pjPath, 'utf-8')).files;
  } catch (e) {
    console.warn(`WARN: ${pkgName} package.json unreadable: ${e.message}`);
    return 0;
  }
  if (!Array.isArray(files) || files.length === 0) {
    console.warn(`WARN: ${pkgName} has no "files" array, skipping.`);
    return 0;
  }

  // Resolve package root once for boundary checks (follows symlinks)
  const pkgRoot = fs.realpathSync(pkgPath);

  let installed = 0;
  for (const item of files) {
    if (typeof item !== 'string' || item.length === 0) {
      console.warn(`WARN: ${pkgName} has invalid files entry (non-string), skipping.`);
      continue;
    }

    const src = path.resolve(pkgPath, item);
    const dest = path.resolve(SKILLS_DIR, item);

    // Security: reject path traversal — both src and dest must stay
    // within their respective base directories.
    const srcReal = fs.existsSync(src) ? fs.realpathSync(src) : src;
    if (!isWithin(srcReal, pkgRoot)) {
      console.error(`ERROR: ${pkgName} files entry "${item}" escapes package directory — skipping.`);
      continue;
    }
    if (!isWithin(dest, SKILLS_DIR)) {
      console.error(`ERROR: ${pkgName} files entry "${item}" escapes .skills/ directory — skipping.`);
      continue;
    }

    if (!fs.existsSync(src)) {
      console.warn(`WARN: ${pkgName} declares "${item}" but it does not exist.`);
      continue;
    }
    // Remove existing destination (overwrite)
    if (fs.existsSync(dest)) {
      fs.rmSync(dest, { recursive: true, force: true });
    }
    // Ensure parent directory exists
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    // Copy skill directory
    fs.cpSync(src, dest, { recursive: true, dereference: true });
    installed++;
  }
  return installed;
}

function main() {
  if (process.argv.includes('--check')) {
    process.exit(installStateIsCurrent() ? 0 : 1);
  }

  const packages = findSkillPackages();
  if (packages.length === 0) {
    console.error('ERROR: No harmony-skills-* packages found in node_modules/.');
    console.error('       Run "npm install" first.');
    process.exit(1);
  }
  if (!fs.existsSync(SKILLS_DIR)) {
    fs.mkdirSync(SKILLS_DIR, { recursive: true });
  }
  let total = 0;
  for (const pkg of packages) {
    const count = installPackage(pkg.path, pkg.name);
    if (count > 0) {
      console.log(`  ${pkg.name}: ${count} skill(s) installed`);
      total += count;
    }
  }
  writeInstallState(total);
  console.log(`Done: ${total} skill(s) installed to .skills/`);
}

main();
