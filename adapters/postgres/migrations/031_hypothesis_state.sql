-- 031_hypothesis_state: 假设集（GOAL-20261125-117 EC-08）。
--
-- 两张表，形状与 SQLite 的 `hypothesis_sets` / `hypotheses` **逐列同形**：
-- 集合头（run / project / 选中理由 / 内容 digest）+ 一行一候选（陈述 / 证据链接 JSON /
-- 排序 / 是否选中 / 理由）。
--
-- **纯新增表**：不动任何既有表、不改既有列 ⇒ 旧库照常可读（本 migration 不满足
-- 「旧库不可读」的 escalation 条件，也不需要回填）。
CREATE TABLE IF NOT EXISTS hypothesis_sets (
    set_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    selection_rationale TEXT NOT NULL DEFAULT '',
    content_digest TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hypothesis_sets_run ON hypothesis_sets(run_id);

CREATE TABLE IF NOT EXISTS hypotheses (
    set_id TEXT NOT NULL REFERENCES hypothesis_sets(set_id) ON DELETE CASCADE,
    hypothesis_id TEXT NOT NULL,
    statement TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL,
    rank INTEGER NOT NULL,
    selected BOOLEAN NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (set_id, hypothesis_id)
);
CREATE INDEX IF NOT EXISTS idx_hypotheses_rank ON hypotheses(set_id, rank);
