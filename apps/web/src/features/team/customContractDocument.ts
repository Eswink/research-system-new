/**
 * 契约文档的本地解析（GOAL-20261214-125 EC-02）。
 *
 * 只做一件事：把用户粘贴的文本解析成 JSON 对象。**不**做 schema 校验、不猜必填字段
 * —— 校验的权威是服务端（与 `examples/*.schema.json` 同源）。本地解析的唯一目的是
 * 「把语法错误在发请求之前说清楚」，以及给返回值一个可判别的联合类型。
 */

export type ParseOutcome = Record<string, unknown>;

const EXPECTED_OBJECT = "a JSON object (\u007b…\u007d)";

/** 解析为对象；返回字符串就是可显示的本地错误（不用 throw 让调用方漏 catch）。 */
export function parseDocument(text: string, zh: boolean): ParseOutcome | string {
  if (text.trim() === "") return zh ? "文档为空" : "Document is empty";
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return zh ? `JSON 解析失败：${message}` : `JSON parse failed: ${message}`;
  }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    return zh ? `文档必须是${EXPECTED_OBJECT}` : `Document must be ${EXPECTED_OBJECT}`;
  }
  return parsed as Record<string, unknown>;
}
