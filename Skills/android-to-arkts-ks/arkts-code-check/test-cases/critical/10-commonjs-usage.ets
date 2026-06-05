// 测试用例：禁止使用 CommonJS
// 预期：应检测出 6 个违规

// ❌ Case 1: 使用 require()
const fs = require('fs');

// ❌ Case 2: require 其他模块
const path = require('path');
const http = require('http');

// ❌ Case 3: module.exports
module.exports = {
  foo: 'bar',
  baz: 123
};

// ❌ Case 4: exports.xxx
exports.myFunction = function() {
  return 'test';
};

// ❌ Case 5: exports 多个成员
exports.value = 42;
exports.helper = () => {};

// ✅ Case 6: ES6 import（推荐方式）
import fs from 'fs';
import path from 'path';
import { readFile, writeFile } from 'fs';

// ✅ Case 7: ES6 export（推荐方式）
export const myFunction = () => {
  return 'test';
};

export const value = 42;
export const helper = () => {};

// ✅ Case 8: ES6 default export
export default {
  foo: 'bar',
  baz: 123
};

// ✅ Case 9: 注释中的 require（不应报错）
// 这是一个注释：const x = require('module');
