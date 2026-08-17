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
 * Usage:
 *   node scripts/install_skills.js
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const NODE_MODULES = path.join(ROOT, 'node_modules');
const SKILLS_DIR = path.join(ROOT, '.skills');
const PREFIX = 'harmony-skills-';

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
  let installed = 0;
  for (const item of files) {
    const src = path.join(pkgPath, item);
    const dest = path.join(SKILLS_DIR, item);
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
  console.log(`Done: ${total} skill(s) installed to .skills/`);
}

main();
