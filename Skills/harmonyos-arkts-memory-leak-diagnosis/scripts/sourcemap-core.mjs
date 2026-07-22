/**
 * sourcemap-core.mjs
 * Source-map consumer and ArkTS node deobfuscation helpers.
 *
 * Extracted from the former sourcemap-resolver.mjs inline engine.
 * Exported API:
 *   - resolveNode(node, sourceMaps, errors?): boolean
 *   - resolveBatch(stage1Output, sourceMaps): string[]
 *   - SourceMapGenerator
 *   - SourceMapConsumer
 */
var ge = {}, X = {}, te = {}, ae = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".split("");
te.encode = function(n) {
  if (0 <= n && n < ae.length)
    return ae[n];
  throw new TypeError("Must be between 0 and 63: " + n);
};
te.decode = function(n) {
  var e = 65, r = 90, t = 97, o = 122, i = 48, u = 57, c = 43, s = 47, f = 26, h = 52;
  return e <= n && n <= r ? n - e : t <= n && n <= o ? n - t + f : i <= n && n <= u ? n - i + h : n == c ? 62 : n == s ? 63 : -1;
};
var de = te, oe = 5, pe = 1 << oe, ve = pe - 1, _e = pe;
function Ee(n) {
  return n < 0 ? (-n << 1) + 1 : (n << 1) + 0;
}
function be(n) {
  var e = (n & 1) === 1, r = n >> 1;
  return e ? -r : r;
}
X.encode = function(e) {
  var r = "", t, o = Ee(e);
  do
    t = o & ve, o >>>= oe, o > 0 && (t |= _e), r += de.encode(t);
  while (o > 0);
  return r;
};
X.decode = function(e, r, t) {
  var o = e.length, i = 0, u = 0, c, s;
  do {
    if (r >= o)
      throw new Error("Expected more digits in base 64 VLQ value.");
    if (s = de.decode(e.charCodeAt(r++)), s === -1)
      throw new Error("Invalid base64 digit: " + e.charAt(r - 1));
    c = !!(s & _e), s &= ve, i = i + (s << u), u += oe;
  } while (c);
  t.value = be(i), t.rest = r;
};
var x = {};
(function(n) {
  function e(l, a, v) {
    if (a in l)
      return l[a];
    if (arguments.length === 3)
      return v;
    throw new Error('"' + a + '" is a required argument.');
  }
  n.getArg = e;
  var r = /^(?:([\w+\-.]+):)?\/\/(?:(\w+:\w+)@)?([\w.-]*)(?::(\d+))?(.*)$/, t = /^data:.+\,.+$/;
  function o(l) {
    var a = l.match(r);
    return a ? {
      scheme: a[1],
      auth: a[2],
      host: a[3],
      port: a[4],
      path: a[5]
    } : null;
  }
  n.urlParse = o;
  function i(l) {
    var a = "";
    return l.scheme && (a += l.scheme + ":"), a += "//", l.auth && (a += l.auth + "@"), l.host && (a += l.host), l.port && (a += ":" + l.port), l.path && (a += l.path), a;
  }
  n.urlGenerate = i;
  function u(l) {
    var a = l, v = o(l);
    if (v) {
      if (!v.path)
        return l;
      a = v.path;
    }
    for (var d = n.isAbsolute(a), A = a.split(/\/+/), z, W = 0, P = A.length - 1; P >= 0; P--)
      z = A[P], z === "." ? A.splice(P, 1) : z === ".." ? W++ : W > 0 && (z === "" ? (A.splice(P + 1, W), W = 0) : (A.splice(P, 2), W--));
    return a = A.join("/"), a === "" && (a = d ? "/" : "."), v ? (v.path = a, i(v)) : a;
  }
  n.normalize = u;
  function c(l, a) {
    l === "" && (l = "."), a === "" && (a = ".");
    var v = o(a), d = o(l);
    if (d && (l = d.path || "/"), v && !v.scheme)
      return d && (v.scheme = d.scheme), i(v);
    if (v || a.match(t))
      return a;
    if (d && !d.host && !d.path)
      return d.host = a, i(d);
    var A = a.charAt(0) === "/" ? a : u(l.replace(/\/+$/, "") + "/" + a);
    return d ? (d.path = A, i(d)) : A;
  }
  n.join = c, n.isAbsolute = function(l) {
    return l.charAt(0) === "/" || r.test(l);
  };
  function s(l, a) {
    l === "" && (l = "."), l = l.replace(/\/$/, "");
    for (var v = 0; a.indexOf(l + "/") !== 0; ) {
      var d = l.lastIndexOf("/");
      if (d < 0 || (l = l.slice(0, d), l.match(/^([^\/]+:\/)?\/*$/)))
        return a;
      ++v;
    }
    return Array(v + 1).join("../") + a.substr(l.length + 1);
  }
  n.relative = s;
  var f = function() {
    var l = /* @__PURE__ */ Object.create(null);
    return !("__proto__" in l);
  }();
  function h(l) {
    return l;
  }
  function _(l) {
    return m(l) ? "$" + l : l;
  }
  n.toSetString = f ? h : _;
  function p(l) {
    return m(l) ? l.slice(1) : l;
  }
  n.fromSetString = f ? h : p;
  function m(l) {
    if (!l)
      return !1;
    var a = l.length;
    if (a < 9 || l.charCodeAt(a - 1) !== 95 || l.charCodeAt(a - 2) !== 95 || l.charCodeAt(a - 3) !== 111 || l.charCodeAt(a - 4) !== 116 || l.charCodeAt(a - 5) !== 111 || l.charCodeAt(a - 6) !== 114 || l.charCodeAt(a - 7) !== 112 || l.charCodeAt(a - 8) !== 95 || l.charCodeAt(a - 9) !== 95)
      return !1;
    for (var v = a - 10; v >= 0; v--)
      if (l.charCodeAt(v) !== 36)
        return !1;
    return !0;
  }
  function w(l, a, v) {
    var d = b(l.source, a.source);
    return d !== 0 || (d = l.originalLine - a.originalLine, d !== 0) || (d = l.originalColumn - a.originalColumn, d !== 0 || v) || (d = l.generatedColumn - a.generatedColumn, d !== 0) || (d = l.generatedLine - a.generatedLine, d !== 0) ? d : b(l.name, a.name);
  }
  n.compareByOriginalPositions = w;
  function M(l, a, v) {
    var d = l.generatedLine - a.generatedLine;
    return d !== 0 || (d = l.generatedColumn - a.generatedColumn, d !== 0 || v) || (d = b(l.source, a.source), d !== 0) || (d = l.originalLine - a.originalLine, d !== 0) || (d = l.originalColumn - a.originalColumn, d !== 0) ? d : b(l.name, a.name);
  }
  n.compareByGeneratedPositionsDeflated = M;
  function b(l, a) {
    return l === a ? 0 : l === null ? 1 : a === null ? -1 : l > a ? 1 : -1;
  }
  function C(l, a) {
    var v = l.generatedLine - a.generatedLine;
    return v !== 0 || (v = l.generatedColumn - a.generatedColumn, v !== 0) || (v = b(l.source, a.source), v !== 0) || (v = l.originalLine - a.originalLine, v !== 0) || (v = l.originalColumn - a.originalColumn, v !== 0) ? v : b(l.name, a.name);
  }
  n.compareByGeneratedPositionsInflated = C;
  function G(l) {
    return JSON.parse(l.replace(/^\)]}'[^\n]*\n/, ""));
  }
  n.parseSourceMapInput = G;
  function U(l, a, v) {
    if (a = a || "", l && (l[l.length - 1] !== "/" && a[0] !== "/" && (l += "/"), a = l + a), v) {
      var d = o(v);
      if (!d)
        throw new Error("sourceMapURL could not be parsed");
      if (d.path) {
        var A = d.path.lastIndexOf("/");
        A >= 0 && (d.path = d.path.substring(0, A + 1));
      }
      a = c(i(d), a);
    }
    return u(a);
  }
  n.computeSourceURL = U;
})(x);
var ie = {}, se = x, ue = Object.prototype.hasOwnProperty, I = typeof Map < "u";
function R() {
  this._array = [], this._set = I ? /* @__PURE__ */ new Map() : /* @__PURE__ */ Object.create(null);
}
R.fromArray = function(e, r) {
  for (var t = new R(), o = 0, i = e.length; o < i; o++)
    t.add(e[o], r);
  return t;
};
R.prototype.size = function() {
  return I ? this._set.size : Object.getOwnPropertyNames(this._set).length;
};
R.prototype.add = function(e, r) {
  var t = I ? e : se.toSetString(e), o = I ? this.has(e) : ue.call(this._set, t), i = this._array.length;
  (!o || r) && this._array.push(e), o || (I ? this._set.set(e, i) : this._set[t] = i);
};
R.prototype.has = function(e) {
  if (I)
    return this._set.has(e);
  var r = se.toSetString(e);
  return ue.call(this._set, r);
};
R.prototype.indexOf = function(e) {
  if (I) {
    var r = this._set.get(e);
    if (r >= 0)
      return r;
  } else {
    var t = se.toSetString(e);
    if (ue.call(this._set, t))
      return this._set[t];
  }
  throw new Error('"' + e + '" is not in the set.');
};
R.prototype.at = function(e) {
  if (e >= 0 && e < this._array.length)
    return this._array[e];
  throw new Error("No element indexed by " + e);
};
R.prototype.toArray = function() {
  return this._array.slice();
};
ie.ArraySet = R;
var me = {}, ye = x;
function Ne(n, e) {
  var r = n.generatedLine, t = e.generatedLine, o = n.generatedColumn, i = e.generatedColumn;
  return t > r || t == r && i >= o || ye.compareByGeneratedPositionsInflated(n, e) <= 0;
}
function Y() {
  this._array = [], this._sorted = !0, this._last = { generatedLine: -1, generatedColumn: 0 };
}
Y.prototype.unsortedForEach = function(e, r) {
  this._array.forEach(e, r);
};
Y.prototype.add = function(e) {
  Ne(this._last, e) ? (this._last = e, this._array.push(e)) : (this._sorted = !1, this._array.push(e));
};
Y.prototype.toArray = function() {
  return this._sorted || (this._array.sort(ye.compareByGeneratedPositionsInflated), this._sorted = !0), this._array;
};
me.MappingList = Y;
var $ = X, S = x, V = ie.ArraySet, Re = me.MappingList;
function E(n) {
  n || (n = {}), this._file = S.getArg(n, "file", null), this._sourceRoot = S.getArg(n, "sourceRoot", null), this._skipValidation = S.getArg(n, "skipValidation", !1), this._sources = new V(), this._names = new V(), this._mappings = new Re(), this._sourcesContents = null;
}
E.prototype._version = 3;
E.fromSourceMap = function(e) {
  var r = e.sourceRoot, t = new E({
    file: e.file,
    sourceRoot: r
  });
  return e.eachMapping(function(o) {
    var i = {
      generated: {
        line: o.generatedLine,
        column: o.generatedColumn
      }
    };
    o.source != null && (i.source = o.source, r != null && (i.source = S.relative(r, i.source)), i.original = {
      line: o.originalLine,
      column: o.originalColumn
    }, o.name != null && (i.name = o.name)), t.addMapping(i);
  }), e.sources.forEach(function(o) {
    var i = o;
    r !== null && (i = S.relative(r, o)), t._sources.has(i) || t._sources.add(i);
    var u = e.sourceContentFor(o);
    u != null && t.setSourceContent(o, u);
  }), t;
};
E.prototype.addMapping = function(e) {
  var r = S.getArg(e, "generated"), t = S.getArg(e, "original", null), o = S.getArg(e, "source", null), i = S.getArg(e, "name", null);
  this._skipValidation || this._validateMapping(r, t, o, i), o != null && (o = String(o), this._sources.has(o) || this._sources.add(o)), i != null && (i = String(i), this._names.has(i) || this._names.add(i)), this._mappings.add({
    generatedLine: r.line,
    generatedColumn: r.column,
    originalLine: t != null && t.line,
    originalColumn: t != null && t.column,
    source: o,
    name: i
  });
};
E.prototype.setSourceContent = function(e, r) {
  var t = e;
  this._sourceRoot != null && (t = S.relative(this._sourceRoot, t)), r != null ? (this._sourcesContents || (this._sourcesContents = /* @__PURE__ */ Object.create(null)), this._sourcesContents[S.toSetString(t)] = r) : this._sourcesContents && (delete this._sourcesContents[S.toSetString(t)], Object.keys(this._sourcesContents).length === 0 && (this._sourcesContents = null));
};
E.prototype.applySourceMap = function(e, r, t) {
  var o = r;
  if (r == null) {
    if (e.file == null)
      throw new Error(
        `SourceMapGenerator.prototype.applySourceMap requires either an explicit source file, or the source map's "file" property. Both were omitted.`
      );
    o = e.file;
  }
  var i = this._sourceRoot;
  i != null && (o = S.relative(i, o));
  var u = new V(), c = new V();
  this._mappings.unsortedForEach(function(s) {
    if (s.source === o && s.originalLine != null) {
      var f = e.originalPositionFor({
        line: s.originalLine,
        column: s.originalColumn
      });
      f.source != null && (s.source = f.source, t != null && (s.source = S.join(t, s.source)), i != null && (s.source = S.relative(i, s.source)), s.originalLine = f.line, s.originalColumn = f.column, f.name != null && (s.name = f.name));
    }
    var h = s.source;
    h != null && !u.has(h) && u.add(h);
    var _ = s.name;
    _ != null && !c.has(_) && c.add(_);
  }, this), this._sources = u, this._names = c, e.sources.forEach(function(s) {
    var f = e.sourceContentFor(s);
    f != null && (t != null && (s = S.join(t, s)), i != null && (s = S.relative(i, s)), this.setSourceContent(s, f));
  }, this);
};
E.prototype._validateMapping = function(e, r, t, o) {
  if (r && typeof r.line != "number" && typeof r.column != "number")
    throw new Error(
      "original.line and original.column are not numbers -- you probably meant to omit the original mapping entirely and only map the generated position. If so, pass null for the original mapping instead of an object with empty or null values."
    );
  if (!(e && "line" in e && "column" in e && e.line > 0 && e.column >= 0 && !r && !t && !o)) {
    if (e && "line" in e && "column" in e && r && "line" in r && "column" in r && e.line > 0 && e.column >= 0 && r.line > 0 && r.column >= 0 && t)
      return;
    throw new Error("Invalid mapping: " + JSON.stringify({
      generated: e,
      source: t,
      original: r,
      name: o
    }));
  }
};
E.prototype._serializeMappings = function() {
  for (var e = 0, r = 1, t = 0, o = 0, i = 0, u = 0, c = "", s, f, h, _, p = this._mappings.toArray(), m = 0, w = p.length; m < w; m++) {
    if (f = p[m], s = "", f.generatedLine !== r)
      for (e = 0; f.generatedLine !== r; )
        s += ";", r++;
    else if (m > 0) {
      if (!S.compareByGeneratedPositionsInflated(f, p[m - 1]))
        continue;
      s += ",";
    }
    s += $.encode(f.generatedColumn - e), e = f.generatedColumn, f.source != null && (_ = this._sources.indexOf(f.source), s += $.encode(_ - u), u = _, s += $.encode(f.originalLine - 1 - o), o = f.originalLine - 1, s += $.encode(f.originalColumn - t), t = f.originalColumn, f.name != null && (h = this._names.indexOf(f.name), s += $.encode(h - i), i = h)), c += s;
  }
  return c;
};
E.prototype._generateSourcesContent = function(e, r) {
  return e.map(function(t) {
    if (!this._sourcesContents)
      return null;
    r != null && (t = S.relative(r, t));
    var o = S.toSetString(t);
    return Object.prototype.hasOwnProperty.call(this._sourcesContents, o) ? this._sourcesContents[o] : null;
  }, this);
};
E.prototype.toJSON = function() {
  var e = {
    version: this._version,
    sources: this._sources.toArray(),
    names: this._names.toArray(),
    mappings: this._serializeMappings()
  };
  return this._file != null && (e.file = this._file), this._sourceRoot != null && (e.sourceRoot = this._sourceRoot), this._sourcesContents && (e.sourcesContent = this._generateSourcesContent(e.sources, e.sourceRoot)), e;
};
E.prototype.toString = function() {
  return JSON.stringify(this.toJSON());
};
ge.SourceMapGenerator = E;
var H = {}, Se = {};
(function(n) {
  n.GREATEST_LOWER_BOUND = 1, n.LEAST_UPPER_BOUND = 2;
  function e(r, t, o, i, u, c) {
    var s = Math.floor((t - r) / 2) + r, f = u(o, i[s], !0);
    return f === 0 ? s : f > 0 ? t - s > 1 ? e(s, t, o, i, u, c) : c == n.LEAST_UPPER_BOUND ? t < i.length ? t : -1 : s : s - r > 1 ? e(r, s, o, i, u, c) : c == n.LEAST_UPPER_BOUND ? s : r < 0 ? -1 : r;
  }
  n.search = function(t, o, i, u) {
    if (o.length === 0)
      return -1;
    var c = e(
      -1,
      o.length,
      t,
      o,
      i,
      u || n.GREATEST_LOWER_BOUND
    );
    if (c < 0)
      return -1;
    for (; c - 1 >= 0 && i(o[c], o[c - 1], !0) === 0; )
      --c;
    return c;
  };
})(Se);
var Ce = {};
function re(n, e, r) {
  var t = n[e];
  n[e] = n[r], n[r] = t;
}
function Ge(n, e) {
  return Math.round(n + Math.random() * (e - n));
}
function ne(n, e, r, t) {
  if (r < t) {
    var o = Ge(r, t), i = r - 1;
    re(n, o, t);
    for (var u = n[t], c = r; c < t; c++)
      e(n[c], u) <= 0 && (i += 1, re(n, i, c));
    re(n, i + 1, c);
    var s = i + 1;
    ne(n, e, r, s - 1), ne(n, e, s + 1, t);
  }
}
Ce.quickSort = function(n, e) {
  ne(n, e, 0, n.length - 1);
};
var g = x, le = Se, T = ie.ArraySet, Ie = X, B = Ce.quickSort;
function y(n, e) {
  var r = n;
  return typeof n == "string" && (r = g.parseSourceMapInput(n)), r.sections != null ? new N(r, e) : new L(r, e);
}
y.fromSourceMap = function(n, e) {
  return L.fromSourceMap(n, e);
};
y.prototype._version = 3;
y.prototype.__generatedMappings = null;
Object.defineProperty(y.prototype, "_generatedMappings", {
  configurable: !0,
  enumerable: !0,
  get: function() {
    return this.__generatedMappings || this._parseMappings(this._mappings, this.sourceRoot), this.__generatedMappings;
  }
});
y.prototype.__originalMappings = null;
Object.defineProperty(y.prototype, "_originalMappings", {
  configurable: !0,
  enumerable: !0,
  get: function() {
    return this.__originalMappings || this._parseMappings(this._mappings, this.sourceRoot), this.__originalMappings;
  }
});
y.prototype._charIsMappingSeparator = function(e, r) {
  var t = e.charAt(r);
  return t === ";" || t === ",";
};
y.prototype._parseMappings = function(e, r) {
  throw new Error("Subclasses must implement _parseMappings");
};
y.GENERATED_ORDER = 1;
y.ORIGINAL_ORDER = 2;
y.GREATEST_LOWER_BOUND = 1;
y.LEAST_UPPER_BOUND = 2;
y.prototype.eachMapping = function(e, r, t) {
  var o = r || null, i = t || y.GENERATED_ORDER, u;
  switch (i) {
    case y.GENERATED_ORDER:
      u = this._generatedMappings;
      break;
    case y.ORIGINAL_ORDER:
      u = this._originalMappings;
      break;
    default:
      throw new Error("Unknown order of iteration.");
  }
  var c = this.sourceRoot;
  u.map(function(s) {
    var f = s.source === null ? null : this._sources.at(s.source);
    return f = g.computeSourceURL(c, f, this._sourceMapURL), {
      source: f,
      generatedLine: s.generatedLine,
      generatedColumn: s.generatedColumn,
      originalLine: s.originalLine,
      originalColumn: s.originalColumn,
      name: s.name === null ? null : this._names.at(s.name)
    };
  }, this).forEach(e, o);
};
y.prototype.allGeneratedPositionsFor = function(e) {
  var r = g.getArg(e, "line"), t = {
    source: g.getArg(e, "source"),
    originalLine: r,
    originalColumn: g.getArg(e, "column", 0)
  };
  if (t.source = this._findSourceIndex(t.source), t.source < 0)
    return [];
  var o = [], i = this._findMapping(
    t,
    this._originalMappings,
    "originalLine",
    "originalColumn",
    g.compareByOriginalPositions,
    le.LEAST_UPPER_BOUND
  );
  if (i >= 0) {
    var u = this._originalMappings[i];
    if (e.column === void 0)
      for (var c = u.originalLine; u && u.originalLine === c; )
        o.push({
          line: g.getArg(u, "generatedLine", null),
          column: g.getArg(u, "generatedColumn", null),
          lastColumn: g.getArg(u, "lastGeneratedColumn", null)
        }), u = this._originalMappings[++i];
    else
      for (var s = u.originalColumn; u && u.originalLine === r && u.originalColumn == s; )
        o.push({
          line: g.getArg(u, "generatedLine", null),
          column: g.getArg(u, "generatedColumn", null),
          lastColumn: g.getArg(u, "lastGeneratedColumn", null)
        }), u = this._originalMappings[++i];
  }
  return o;
};
H.SourceMapConsumer = y;
function L(n, e) {
  var r = n;
  typeof n == "string" && (r = g.parseSourceMapInput(n));
  var t = g.getArg(r, "version"), o = g.getArg(r, "sources"), i = g.getArg(r, "names", []), u = g.getArg(r, "sourceRoot", null), c = g.getArg(r, "sourcesContent", null), s = g.getArg(r, "mappings"), f = g.getArg(r, "file", null);
  if (t != this._version)
    throw new Error("Unsupported version: " + t);
  u && (u = g.normalize(u)), o = o.map(String).map(g.normalize).map(function(h) {
    return u && g.isAbsolute(u) && g.isAbsolute(h) ? g.relative(u, h) : h;
  }), this._names = T.fromArray(i.map(String), !0), this._sources = T.fromArray(o, !0), this._absoluteSources = this._sources.toArray().map(function(h) {
    return g.computeSourceURL(u, h, e);
  }), this.sourceRoot = u, this.sourcesContent = c, this._mappings = s, this._sourceMapURL = e, this.file = f;
}
L.prototype = Object.create(y.prototype);
L.prototype.consumer = y;
L.prototype._findSourceIndex = function(n) {
  var e = n;
  if (this.sourceRoot != null && (e = g.relative(this.sourceRoot, e)), this._sources.has(e))
    return this._sources.indexOf(e);
  var r;
  for (r = 0; r < this._absoluteSources.length; ++r)
    if (this._absoluteSources[r] == n)
      return r;
  return -1;
};
L.fromSourceMap = function(e, r) {
  var t = Object.create(L.prototype), o = t._names = T.fromArray(e._names.toArray(), !0), i = t._sources = T.fromArray(e._sources.toArray(), !0);
  t.sourceRoot = e._sourceRoot, t.sourcesContent = e._generateSourcesContent(
    t._sources.toArray(),
    t.sourceRoot
  ), t.file = e._file, t._sourceMapURL = r, t._absoluteSources = t._sources.toArray().map(function(m) {
    return g.computeSourceURL(t.sourceRoot, m, r);
  });
  for (var u = e._mappings.toArray().slice(), c = t.__generatedMappings = [], s = t.__originalMappings = [], f = 0, h = u.length; f < h; f++) {
    var _ = u[f], p = new Le();
    p.generatedLine = _.generatedLine, p.generatedColumn = _.generatedColumn, _.source && (p.source = i.indexOf(_.source), p.originalLine = _.originalLine, p.originalColumn = _.originalColumn, _.name && (p.name = o.indexOf(_.name)), s.push(p)), c.push(p);
  }
  return B(t.__originalMappings, g.compareByOriginalPositions), t;
};
L.prototype._version = 3;
Object.defineProperty(L.prototype, "sources", {
  get: function() {
    return this._absoluteSources.slice();
  }
});
function Le() {
  this.generatedLine = 0, this.generatedColumn = 0, this.source = null, this.originalLine = null, this.originalColumn = null, this.name = null;
}
L.prototype._parseMappings = function(e, r) {
  for (var t = 1, o = 0, i = 0, u = 0, c = 0, s = 0, f = e.length, h = 0, _ = {}, p = {}, m = [], w = [], M, b, C, G, U; h < f; )
    if (e.charAt(h) === ";")
      t++, h++, o = 0;
    else if (e.charAt(h) === ",")
      h++;
    else {
      for (M = new Le(), M.generatedLine = t, G = h; G < f && !this._charIsMappingSeparator(e, G); G++)
        ;
      if (b = e.slice(h, G), C = _[b], C)
        h += b.length;
      else {
        for (C = []; h < G; )
          Ie.decode(e, h, p), U = p.value, h = p.rest, C.push(U);
        if (C.length === 2)
          throw new Error("Found a source, but no line and column");
        if (C.length === 3)
          throw new Error("Found a source and line, but no column");
        _[b] = C;
      }
      M.generatedColumn = o + C[0], o = M.generatedColumn, C.length > 1 && (M.source = c + C[1], c += C[1], M.originalLine = i + C[2], i = M.originalLine, M.originalLine += 1, M.originalColumn = u + C[3], u = M.originalColumn, C.length > 4 && (M.name = s + C[4], s += C[4])), w.push(M), typeof M.originalLine == "number" && m.push(M);
    }
  B(w, g.compareByGeneratedPositionsDeflated), this.__generatedMappings = w, B(m, g.compareByOriginalPositions), this.__originalMappings = m;
};
L.prototype._findMapping = function(e, r, t, o, i, u) {
  if (e[t] <= 0)
    throw new TypeError("Line must be greater than or equal to 1, got " + e[t]);
  if (e[o] < 0)
    throw new TypeError("Column must be greater than or equal to 0, got " + e[o]);
  return le.search(e, r, i, u);
};
L.prototype.computeColumnSpans = function() {
  for (var e = 0; e < this._generatedMappings.length; ++e) {
    var r = this._generatedMappings[e];
    if (e + 1 < this._generatedMappings.length) {
      var t = this._generatedMappings[e + 1];
      if (r.generatedLine === t.generatedLine) {
        r.lastGeneratedColumn = t.generatedColumn - 1;
        continue;
      }
    }
    r.lastGeneratedColumn = 1 / 0;
  }
};
L.prototype.originalPositionFor = function(e) {
  var r = {
    generatedLine: g.getArg(e, "line"),
    generatedColumn: g.getArg(e, "column")
  }, t = this._findMapping(
    r,
    this._generatedMappings,
    "generatedLine",
    "generatedColumn",
    g.compareByGeneratedPositionsDeflated,
    g.getArg(e, "bias", y.GREATEST_LOWER_BOUND)
  );
  if (t >= 0) {
    var o = this._generatedMappings[t];
    if (o.generatedLine === r.generatedLine) {
      var i = g.getArg(o, "source", null);
      i !== null && (i = this._sources.at(i), i = g.computeSourceURL(this.sourceRoot, i, this._sourceMapURL));
      var u = g.getArg(o, "name", null);
      return u !== null && (u = this._names.at(u)), {
        source: i,
        line: g.getArg(o, "originalLine", null),
        column: g.getArg(o, "originalColumn", null),
        name: u
      };
    }
  }
  return {
    source: null,
    line: null,
    column: null,
    name: null
  };
};
L.prototype.hasContentsOfAllSources = function() {
  return this.sourcesContent ? this.sourcesContent.length >= this._sources.size() && !this.sourcesContent.some(function(e) {
    return e == null;
  }) : !1;
};
L.prototype.sourceContentFor = function(e, r) {
  if (!this.sourcesContent)
    return null;
  var t = this._findSourceIndex(e);
  if (t >= 0)
    return this.sourcesContent[t];
  var o = e;
  this.sourceRoot != null && (o = g.relative(this.sourceRoot, o));
  var i;
  if (this.sourceRoot != null && (i = g.urlParse(this.sourceRoot))) {
    var u = o.replace(/^file:\/\//, "");
    if (i.scheme == "file" && this._sources.has(u))
      return this.sourcesContent[this._sources.indexOf(u)];
    if ((!i.path || i.path == "/") && this._sources.has("/" + o))
      return this.sourcesContent[this._sources.indexOf("/" + o)];
  }
  if (r)
    return null;
  throw new Error('"' + o + '" is not in the SourceMap.');
};
L.prototype.generatedPositionFor = function(e) {
  var r = g.getArg(e, "source");
  if (r = this._findSourceIndex(r), r < 0)
    return {
      line: null,
      column: null,
      lastColumn: null
    };
  var t = {
    source: r,
    originalLine: g.getArg(e, "line"),
    originalColumn: g.getArg(e, "column")
  }, o = this._findMapping(
    t,
    this._originalMappings,
    "originalLine",
    "originalColumn",
    g.compareByOriginalPositions,
    g.getArg(e, "bias", y.GREATEST_LOWER_BOUND)
  );
  if (o >= 0) {
    var i = this._originalMappings[o];
    if (i.source === t.source)
      return {
        line: g.getArg(i, "generatedLine", null),
        column: g.getArg(i, "generatedColumn", null),
        lastColumn: g.getArg(i, "lastGeneratedColumn", null)
      };
  }
  return {
    line: null,
    column: null,
    lastColumn: null
  };
};
H.BasicSourceMapConsumer = L;
function N(n, e) {
  var r = n;
  typeof n == "string" && (r = g.parseSourceMapInput(n));
  var t = g.getArg(r, "version"), o = g.getArg(r, "sections");
  if (t != this._version)
    throw new Error("Unsupported version: " + t);
  this._sources = new T(), this._names = new T();
  var i = {
    line: -1,
    column: 0
  };
  this._sections = o.map(function(u) {
    if (u.url)
      throw new Error("Support for url field in sections not implemented.");
    var c = g.getArg(u, "offset"), s = g.getArg(c, "line"), f = g.getArg(c, "column");
    if (s < i.line || s === i.line && f < i.column)
      throw new Error("Section offsets must be ordered and non-overlapping.");
    return i = c, {
      generatedOffset: {
        // The offset fields are 0-based, but we use 1-based indices when
        // encoding/decoding from VLQ.
        generatedLine: s + 1,
        generatedColumn: f + 1
      },
      consumer: new y(g.getArg(u, "map"), e)
    };
  });
}
N.prototype = Object.create(y.prototype);
N.prototype.constructor = y;
N.prototype._version = 3;
Object.defineProperty(N.prototype, "sources", {
  get: function() {
    for (var n = [], e = 0; e < this._sections.length; e++)
      for (var r = 0; r < this._sections[e].consumer.sources.length; r++)
        n.push(this._sections[e].consumer.sources[r]);
    return n;
  }
});
N.prototype.originalPositionFor = function(e) {
  var r = {
    generatedLine: g.getArg(e, "line"),
    generatedColumn: g.getArg(e, "column")
  }, t = le.search(
    r,
    this._sections,
    function(i, u) {
      var c = i.generatedLine - u.generatedOffset.generatedLine;
      return c || i.generatedColumn - u.generatedOffset.generatedColumn;
    }
  ), o = this._sections[t];
  return o ? o.consumer.originalPositionFor({
    line: r.generatedLine - (o.generatedOffset.generatedLine - 1),
    column: r.generatedColumn - (o.generatedOffset.generatedLine === r.generatedLine ? o.generatedOffset.generatedColumn - 1 : 0),
    bias: e.bias
  }) : {
    source: null,
    line: null,
    column: null,
    name: null
  };
};
N.prototype.hasContentsOfAllSources = function() {
  return this._sections.every(function(e) {
    return e.consumer.hasContentsOfAllSources();
  });
};
N.prototype.sourceContentFor = function(e, r) {
  for (var t = 0; t < this._sections.length; t++) {
    var o = this._sections[t], i = o.consumer.sourceContentFor(e, !0);
    if (i)
      return i;
  }
  if (r)
    return null;
  throw new Error('"' + e + '" is not in the SourceMap.');
};
N.prototype.generatedPositionFor = function(e) {
  for (var r = 0; r < this._sections.length; r++) {
    var t = this._sections[r];
    if (t.consumer._findSourceIndex(g.getArg(e, "source")) !== -1) {
      var o = t.consumer.generatedPositionFor(e);
      if (o) {
        var i = {
          line: o.line + (t.generatedOffset.generatedLine - 1),
          column: o.column + (t.generatedOffset.generatedLine === o.line ? t.generatedOffset.generatedColumn - 1 : 0)
        };
        return i;
      }
    }
  }
  return {
    line: null,
    column: null
  };
};
N.prototype._parseMappings = function(e, r) {
  this.__generatedMappings = [], this.__originalMappings = [];
  for (var t = 0; t < this._sections.length; t++)
    for (var o = this._sections[t], i = o.consumer._generatedMappings, u = 0; u < i.length; u++) {
      var c = i[u], s = o.consumer._sources.at(c.source);
      s = g.computeSourceURL(o.consumer.sourceRoot, s, this._sourceMapURL), this._sources.add(s), s = this._sources.indexOf(s);
      var f = null;
      c.name && (f = o.consumer._names.at(c.name), this._names.add(f), f = this._names.indexOf(f));
      var h = {
        source: s,
        generatedLine: c.generatedLine + (o.generatedOffset.generatedLine - 1),
        generatedColumn: c.generatedColumn + (o.generatedOffset.generatedLine === c.generatedLine ? o.generatedOffset.generatedColumn - 1 : 0),
        originalLine: c.originalLine,
        originalColumn: c.originalColumn,
        name: f
      };
      this.__generatedMappings.push(h), typeof h.originalLine == "number" && this.__originalMappings.push(h);
    }
  B(this.__generatedMappings, g.compareByGeneratedPositionsDeflated), B(this.__originalMappings, g.compareByOriginalPositions);
};
H.IndexedSourceMapConsumer = N;
var Pe = ge.SourceMapGenerator, k = x, Te = /(\r?\n)/, je = 10, F = "$$$isSourceNode$$$";
function O(n, e, r, t, o) {
  this.children = [], this.sourceContents = {}, this.line = n ?? null, this.column = e ?? null, this.source = r ?? null, this.name = o ?? null, this[F] = !0, t != null && this.add(t);
}
O.fromStringWithSourceMap = function(e, r, t) {
  var o = new O(), i = e.split(Te), u = 0, c = function() {
    var p = w(), m = w() || "";
    return p + m;
    function w() {
      return u < i.length ? i[u++] : void 0;
    }
  }, s = 1, f = 0, h = null;
  return r.eachMapping(function(p) {
    if (h !== null)
      if (s < p.generatedLine)
        _(h, c()), s++, f = 0;
      else {
        var m = i[u] || "", w = m.substr(0, p.generatedColumn - f);
        i[u] = m.substr(p.generatedColumn - f), f = p.generatedColumn, _(h, w), h = p;
        return;
      }
    for (; s < p.generatedLine; )
      o.add(c()), s++;
    if (f < p.generatedColumn) {
      var m = i[u] || "";
      o.add(m.substr(0, p.generatedColumn)), i[u] = m.substr(p.generatedColumn), f = p.generatedColumn;
    }
    h = p;
  }, this), u < i.length && (h && _(h, c()), o.add(i.splice(u).join(""))), r.sources.forEach(function(p) {
    var m = r.sourceContentFor(p);
    m != null && (t != null && (p = k.join(t, p)), o.setSourceContent(p, m));
  }), o;
  function _(p, m) {
    if (p === null || p.source === void 0)
      o.add(m);
    else {
      var w = t ? k.join(t, p.source) : p.source;
      o.add(new O(
        p.originalLine,
        p.originalColumn,
        w,
        m,
        p.name
      ));
    }
  }
};
O.prototype.add = function(e) {
  if (Array.isArray(e))
    e.forEach(function(r) {
      this.add(r);
    }, this);
  else if (e[F] || typeof e == "string")
    e && this.children.push(e);
  else
    throw new TypeError(
      "Expected a SourceNode, string, or an array of SourceNodes and strings. Got " + e
    );
  return this;
};
O.prototype.prepend = function(e) {
  if (Array.isArray(e))
    for (var r = e.length - 1; r >= 0; r--)
      this.prepend(e[r]);
  else if (e[F] || typeof e == "string")
    this.children.unshift(e);
  else
    throw new TypeError(
      "Expected a SourceNode, string, or an array of SourceNodes and strings. Got " + e
    );
  return this;
};
O.prototype.walk = function(e) {
  for (var r, t = 0, o = this.children.length; t < o; t++)
    r = this.children[t], r[F] ? r.walk(e) : r !== "" && e(r, {
      source: this.source,
      line: this.line,
      column: this.column,
      name: this.name
    });
};
O.prototype.join = function(e) {
  var r, t, o = this.children.length;
  if (o > 0) {
    for (r = [], t = 0; t < o - 1; t++)
      r.push(this.children[t]), r.push(e);
    r.push(this.children[t]), this.children = r;
  }
  return this;
};
O.prototype.replaceRight = function(e, r) {
  var t = this.children[this.children.length - 1];
  return t[F] ? t.replaceRight(e, r) : typeof t == "string" ? this.children[this.children.length - 1] = t.replace(e, r) : this.children.push("".replace(e, r)), this;
};
O.prototype.setSourceContent = function(e, r) {
  this.sourceContents[k.toSetString(e)] = r;
};
O.prototype.walkSourceContents = function(e) {
  for (var r = 0, t = this.children.length; r < t; r++)
    this.children[r][F] && this.children[r].walkSourceContents(e);
  for (var o = Object.keys(this.sourceContents), r = 0, t = o.length; r < t; r++)
    e(k.fromSetString(o[r]), this.sourceContents[o[r]]);
};
O.prototype.toString = function() {
  var e = "";
  return this.walk(function(r) {
    e += r;
  }), e;
};
O.prototype.toStringWithSourceMap = function(e) {
  var r = {
    code: "",
    line: 1,
    column: 0
  }, t = new Pe(e), o = !1, i = null, u = null, c = null, s = null;
  return this.walk(function(f, h) {
    r.code += f, h.source !== null && h.line !== null && h.column !== null ? ((i !== h.source || u !== h.line || c !== h.column || s !== h.name) && t.addMapping({
      source: h.source,
      original: {
        line: h.line,
        column: h.column
      },
      generated: {
        line: r.line,
        column: r.column
      },
      name: h.name
    }), i = h.source, u = h.line, c = h.column, s = h.name, o = !0) : o && (t.addMapping({
      generated: {
        line: r.line,
        column: r.column
      }
    }), i = null, o = !1);
    for (var _ = 0, p = f.length; _ < p; _++)
      f.charCodeAt(_) === je ? (r.line++, r.column = 0, _ + 1 === p ? (i = null, o = !1) : o && t.addMapping({
        source: h.source,
        original: {
          line: h.line,
          column: h.column
        },
        generated: {
          line: r.line,
          column: r.column
        },
        name: h.name
      })) : r.column++;
  }), this.walkSourceContents(function(f, h) {
    t.setSourceContent(f, h);
  }), { code: r.code, map: t };
};
var De = H.SourceMapConsumer;
function q(n) {
  return n.replace(/\\/g, "/");
}
function xe(n) {
  if (!n) return "";
  let e = n.startsWith("#") ? n.slice(1) : n;
  const r = e.indexOf("(");
  r !== -1 && (e = e.slice(0, r));
  const t = e.split(".");
  return t[t.length - 1] || e;
}
function ce(n) {
  return n ? (n.split("/").pop() || n).replace(/\.(ets|ts|tsx|js|mjs)$/i, "") : "";
}
function Fe(n, e, r) {
  const t = r.split("|"), o = q(t[t.length - 1] || r), i = ce(o), u = ce(e);
  let c = 0;
  if (n && i) {
    const s = n.toLowerCase(), f = i.toLowerCase();
    s === f ? c += 10 : (f.includes(s) || s.includes(f)) && (c += 5);
  }
  if (e && o) {
    const s = q(e), f = s.replace(/\.ets$/i, ".ts"), h = s.replace(/\.ts$/i, ".ets");
    o === s || o === f || o === h ? c += 8 : o.endsWith(s) || o.endsWith(f) || o.endsWith(h) ? c += 6 : o.toLowerCase().includes(u.toLowerCase()) && (c += 4);
  }
  return c;
}
function We(n, e, r) {
  const t = Object.keys(r);
  let o = null, i = 0;
  for (const u of t) {
    const c = Fe(n, e, u);
    c > i && (i = c, o = u);
  }
  return i > 0 ? o : null;
}
const Q = /* @__PURE__ */ new Map();
function $e(n, e) {
  if (Q.has(n)) return Q.get(n);
  const r = e[n];
  if (!r) return null;
  try {
    const t = new De(r);
    return Q.set(n, t), t;
  } catch {
    return Q.set(n, null), null;
  }
}
function ke(n, e) {
  for (const r of [0, 4, 8, 12, 16, 20, 24, 28, 32]) {
    const t = n.originalPositionFor({ line: e, column: r });
    if (t && t.source) return t;
  }
  return null;
}
function closestOriginalPositionFallback(n, e) {
  const r = n._generatedMappings;
  if (!r || r.length === 0) return null;
  let t = null, o = 1 / 0;
  for (const i of r) {
    if (i.source !== null && i.originalLine !== null) {
      const u = Math.abs(i.generatedLine - e);
      u < o && (o = u, t = i);
    }
  }
  if (!t) return null;
  const c = n._sources.at(t.source);
  return c ? { source: c, line: t.originalLine, column: t.originalColumn, name: null } : null;
}
function Be(n, e, r = []) {
  if (!n.filePath || typeof n.line != "number") return !1;
  const u = xe(n.node), c = We(u, n.filePath, e);
  if (!c)
    return r.push(
      `No matching source map key found for node "${n.node}" (filePath: ${n.filePath})`
    ), !1;
  const s = $e(c, e);
  if (!s)
    return r.push(`Failed to parse source map for key "${c}"`), !1;
  let f = ke(s, n.line);
  if (!f)
    for (let h = 1; h <= 5; h++) {
      if (f = ke(s, n.line - h) || ke(s, n.line + h), f) break;
    }
  f || (f = closestOriginalPositionFallback(s, n.line));
  return f && f.source ? (n.filePath = q(f.source), n.line = f.line, f.column != null && (n.column = f.column), f.name && (n.node = f.name), !0) : (r.push(
    `Could not resolve original position for node "${n.node}" (compiled: ${n.filePath}:${n.line}) via key "${c}"`
  ), !1);
}
function Je(n, e) {
  const chains = n.processedChains || [];
  if (!chains.length) return [];

  const errors = [];
  let resolvedCount = 0;
  const processed = new WeakSet();

  function tryResolveNode(node) {
    if (!node || processed.has(node)) return;
    processed.add(node);
    if (Be(node, e, errors)) {
      resolvedCount++;
    }
  }

  for (const item of chains) {
    const chain = item.chain || [];
    for (const node of chain) {
      tryResolveNode(node);
    }
    if (item.leakObject) {
      tryResolveNode(item.leakObject);
    }
  }

  // 同步反解 commonPrefix 中的节点（JSON 序列化后它们可能是独立副本）
  const cp = n.commonPrefix;
  if (cp) {
    if (cp.prefixChain) {
      for (const node of cp.prefixChain) {
        tryResolveNode(node);
      }
    }
    tryResolveNode(cp.divergenceNode);
    tryResolveNode(cp.suspectHolder);
  }

  if (resolvedCount > 0) {
    n.deobfuscated = true;
  }
  return errors;
}
export { Be as resolveNode, Je as resolveBatch };
export const SourceMapGenerator = ge.SourceMapGenerator;
export const SourceMapConsumer = De;
