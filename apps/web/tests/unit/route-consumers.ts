/**
 * 「client 方法**有没有调用点**」的解析原语（GOAL-20261214-125 EC-01）。
 *
 * 为什么要有第二层：`backend-route-coverage.test.ts` 的第一层只问「`src/api/*.ts` 里
 * 有没有同形字面量」。**一个方法写出来不调用它**（`libraryClient.detail()`、
 * `memoryClient.validity()`、`runClient.retryTask()` 三处实测）照样通过 ——
 * 那层判的是「写过请求」，不是「界面上点得到」。
 *
 * 第二层把链条补齐成三段，每段都必须真的成立：
 *
 * ```text
 * 路由 ──(1) 同形字面量落在某个 client 方法体内──▶ client 方法
 *      ──(2) 该方法经 barrel `api.<key>` 导出，或直接 import──▶ 导出面
 *      ──(3) 产品代码（src/ 下、除 src/api/）里真的调用了它──▶ 调用点
 * ```
 *
 * **三段都在文件系统上可读**：不跑构建、不读 bundle、不看 localStorage。
 *
 * **为什么「经 barrel 导出」也算一条边**：`src/api/client.ts` 是唯一网络入口的门面，
 * 页面调 `api.runTasks()` 而不是 `runClient.tasks()`；只认后者会把 100+ 条已接线的
 * 路由全判成「无调用点」（实测：只看直接调用时红 113 条里的 7 条是假的，方向相反）。
 *
 * 与判据分开的原因同 `unconsumed-registry.ts`：`node --test` 会把 `*.test.ts` 里的
 * `test(...)` 注册两遍。
 */

import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(HERE, "../../../..");
export const SRC = path.join(ROOT, "apps/web/src");
export const API_DIR = path.join(SRC, "api");
export const BARREL = path.join(API_DIR, "client.ts");

/** 与 `backend-route-coverage.test.ts` 的第一层保持同一套跳过清单。 */
const SKIP_FILES = new Set(["types.ts", "problemText.ts", "http.ts", "legacyShapes.ts"]);

/** 含 `/` 的字符串/模板字面量（引号三种都认；不跨行）。 */
const LITERAL_WITH_SLASH = /[`"']([^`"'\n]*\/[^`"'\n]*)[`"']/g;
/** 短字面量（动作名候选：`"approve"` / `"revoke"` / `"clone"`）。 */
const SHORT_LITERAL = /[`"']([A-Za-z][\w-]*)[`"']/g;

/**
 * 路由身份：`{param}` 与 `${...}` 一律折成 `{p}`，查询串丢弃。
 *
 * 与 `backend-route-coverage.test.ts` 的 `shape()` **逐字一致**（那份是判据的原文，
 * 这份是第二层的实现；两份漂移会让两层判的不是同一批路由 —— 由
 * `route-consumers.test.ts` 的等价性判据钉住）。
 */
export function shape(raw: string): string {
  const withoutQuery = raw.split("?")[0] ?? "";
  const folded = withoutQuery
    .replace(/\$\{[^}]*\}/g, "{p}")
    .replace(/\{[^}]+\}/g, "{p}")
    .replace(/\/+$/, "");
  const trail = folded.endsWith("{p}") ? folded.slice(0, -"{p}".length) : "";
  if (trail !== "" && !trail.endsWith("/")) {
    return trail; // `${suffix}` 形态的查询串
  }
  return folded;
}

function shortWords(text: string): string[] {
  return [...text.matchAll(SHORT_LITERAL)]
    .map((match) => match[1] ?? "")
    .filter((word) => word !== "");
}

/**
 * 一段文本里所有可能的路径形状（与第一层 `moduleShapes` 同构）。
 *
 * 三条放宽都只放宽「参数/前缀从哪来」，**没有**放宽「路径必须有人拼出来」：
 * 前导插值（`${API_BASE}/x`）、后缀片段组合（`${base}/${action}`）、
 * 尾部 `{p}` 用同段短字面量填（`/agents/{p}/clone`）。
 */
export function pathShapes(text: string): Set<string> {
  const words = shortWords(text);
  const prefixes: string[] = [];
  const suffixes: string[] = [];
  for (const match of text.matchAll(LITERAL_WITH_SLASH)) {
    const literal = match[1] ?? "";
    if (!literal.startsWith("/") && !literal.includes("${")) continue;
    const folded = shape(literal);
    if (folded.startsWith("/")) prefixes.push(folded);
    else if (folded.startsWith("{p}/")) suffixes.push(folded.slice("{p}/".length));
  }
  const out = new Set<string>(prefixes);
  for (const prefix of prefixes) {
    if (prefix.endsWith("{p}")) {
      for (const word of words) out.add(shape(`${prefix.slice(0, -"{p}".length)}${word}`));
    }
    for (const suffix of suffixes) {
      out.add(shape(`${prefix}/${suffix}`));
      for (const word of words) out.add(shape(`${prefix}/${suffix.replace("{p}", word)}`));
    }
  }
  for (const suffix of suffixes) out.add(shape(`/${suffix}`));
  return out;
}

/** 一个 client 方法：所属模块导出的对象名 + 方法名 + 它拼得出的路径形状。 */
export interface ClientMethod {
  readonly module: string;
  readonly object: string;
  readonly name: string;
  readonly shapes: ReadonlySet<string>;
}

/**
 * 一个 client 模块里的**方法块**。
 *
 * 切法：`export const <object> = {` 之后，**两个空格缩进**的 `名字(` 是方法起点，
 * 下一个方法起点（或文件尾）是终点。方法体含模块头（`import` / `const base = …`），
 * 因为前缀常量与动作名常写在对象外的模块级。
 */
export function moduleMethods(module: string, text: string): ClientMethod[] {
  const declaration = /export const (\w+)\s*=\s*\{/.exec(text);
  if (declaration === null) return [];
  const object = declaration[1] ?? "";
  const head = text.slice(0, declaration.index + declaration[0].length);
  const starts = [...text.matchAll(/^ {2}(\w+)\(/gm)].map((match) => ({
    at: match.index,
    name: match[1] ?? "",
  }));
  const methods: ClientMethod[] = [];
  for (let index = 0; index < starts.length; index += 1) {
    const start = starts[index];
    if (start === undefined) continue;
    const next = starts[index + 1];
    const end = next === undefined ? text.length : next.at;
    const body = `${head}\n${text.slice(start.at, end)}`;
    methods.push({ module, object, name: start.name, shapes: pathShapes(body) });
  }
  return methods;
}

function clientModuleNames(): string[] {
  return readdirSync(API_DIR)
    .filter((name) => name.endsWith(".ts") && !SKIP_FILES.has(name) && name !== "client.ts")
    .sort();
}

/** 全部 client 方法（跨模块）。 */
export function clientMethods(): ClientMethod[] {
  const out: ClientMethod[] = [];
  for (const module of clientModuleNames()) {
    const text = stripComments(readFileSync(path.join(API_DIR, module), "utf8"));
    out.push(...moduleMethods(module, text));
  }
  return out;
}

/**
 * barrel 映射：`api.<key>` → `{object, name}`。
 *
 * 每个键是一个块（`^  <key>:`），块内**第一个** `xxx.yyy(` 就是它转发的 client 方法。
 * 一个键只认第一个转发目标 —— 复合键（`artifactContentUrl` 之类）只做一次调用。
 */
export function barrelExports(): Map<string, { object: string; name: string }> {
  const text = stripComments(readFileSync(BARREL, "utf8"));
  const out = new Map<string, { object: string; name: string }>();
  const blocks = [...text.matchAll(/^ {2}(\w+):/gm)];
  for (let index = 0; index < blocks.length; index += 1) {
    const block = blocks[index];
    if (block === undefined) continue;
    const next = blocks[index + 1];
    const body = text.slice(block.index, next === undefined ? text.length : next.index);
    const forwarded = /(\w+)\.(\w+)\(/.exec(body);
    if (forwarded === null) continue;
    const object = forwarded[1] ?? "";
    const name = forwarded[2] ?? "";
    // 键名不能是 import 行里的名字（那些在顶格，已被 `^ {2}` 排除），
    // 但块内可能先出现 `withDto(r)` 这类本地 helper —— 只收 client 对象转发。
    if (object !== "withDto") out.set(block[1] ?? "", { object, name });
  }
  return out;
}

/**
 * 去掉字符串字面量与注释，只留**可执行代码**。
 *
 * 为什么必须做（GOAL-20261214-125 EC-01 实测缺陷）：反证臂是「注释掉一个调用点 ⇒ 判据红」。
 * 第一版直接对源文本跑正则，于是 `// api.updateLibrary(...)` 里的调用点**照样被数中**，
 * 反证臂绿 —— 判据对本轮最该抓的那件事完全瞎。
 *
 * 先剥字符串再剥注释：反过来的话，`"http://x"` 里的 `//` 会把行尾当注释吃掉。
 * 模板字面量整体剥掉也安全 —— 调用点不可能写在模板里。
 */
function codeOnly(text: string): string {
  const withoutStrings = text
    .replace(/`(?:[^`\\]|\\[\s\S])*`/g, '""')
    .replace(/"(?:[^"\\]|\\.)*"/g, '""')
    .replace(/'(?:[^'\\]|\\.)*'/g, '""');
  return stripComments(withoutStrings);
}

/**
 * 只去注释、**保留字符串**（解析「方法体拼出哪条路径」时用）。
 *
 * 同一类缺陷的另一面：注释里写的路径不该让一个方法「认领」它没服务的路由 ——
 * 否则真缺调用点的方法会因为一句注释而被算作消费者。
 */
function stripComments(text: string): string {
  return text.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/(^|[^:])\/\/[^\n]*/g, "$1");
}

/** 产品代码（`src/` 下、不含 `src/api/`）里的调用点。 */
export interface CallSites {
  /** `<object>.<name>` 形态的直接调用（含直接 import client 的页面）。 */
  readonly direct: ReadonlySet<string>;
  /** `api.<key>` 形态的 barrel 调用（含仅引用不调用 —— 由判据另判）。 */
  readonly barrel: ReadonlySet<string>;
}

export function productCallSites(): CallSites {
  const direct = new Set<string>();
  const barrel = new Set<string>();
  const walk = (dir: string): void => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name === "api") continue;
        walk(full);
        continue;
      }
      if (!/\.tsx?$/.test(entry.name)) continue;
      const text = codeOnly(readFileSync(full, "utf8"));
      for (const match of text.matchAll(/(?<![\w$])(\w+)\s*\.\s*(\w+)\s*\(/g)) {
        direct.add(`${match[1] ?? ""}.${match[2] ?? ""}`);
      }
      for (const match of text.matchAll(/(?<![\w.$])api\s*\.\s*(\w+)\b/g)) {
        barrel.add(match[1] ?? "");
      }
    }
  };
  walk(SRC);
  return { direct, barrel };
}

/** 这个方法有没有调用点（直接调用，或经 barrel 转发且该键被产品代码调用）。 */
export function isCalled(
  method: ClientMethod,
  sites: CallSites,
  barrel: Map<string, { object: string; name: string }>,
): boolean {
  if (sites.direct.has(`${method.object}.${method.name}`)) return true;
  for (const [key, target] of barrel) {
    if (target.object === method.object && target.name === method.name && sites.barrel.has(key)) {
      return true;
    }
  }
  return false;
}

/** 一条路由的候选 client 方法（方法体拼得出同形路径）。 */
export function methodsForRoute(
  method: string,
  routePath: string,
  methods: ClientMethod[],
): ClientMethod[] {
  const identity = shape(routePath);
  return methods.filter((candidate) => candidate.shapes.has(identity));
}
