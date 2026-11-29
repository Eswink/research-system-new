# GOAL-20261129-118 — ApevonScience 逆向包结构事实

- **来源包**：`ApevonScience逆向分析包.zip`（用户 2026-11-29 提供；第三方材料）。
- **解压位置**：`scratch/apevon-20261129/`（gitignored）。
- **纪律**：**未执行包内任何脚本**（包内任何脚本均未执行）；只做目录列举、frontmatter 键提取与 Markdown 标题提取；
  未复制正文段落、未复制可执行代码。每条声明后给出**包内相对路径**（相对
  `scratch/apevon-20261129/`）；写不出路径的声明不写。

## 1. 顶层布局

| 结构声明 | 包内相对路径 |
| --- | --- |
| 包根有一次级目录 `skills/` / `skills-core/` / `skills-office/` / `skills-agent-browser/` 与三个说明文件 | `README.md`、`goal-plugin-prompts.md`、`skills-inventory.md`、`skills/`、`skills-core/`、`skills-office/`、`skills-agent-browser/` |
| `skills/` 声明为主科研流水线（7 个技能目录） | `skills-inventory.md` §2、`skills/{ai4s-agent,experiment-suite,integrity-auditor,literature-survey,mindmap-render,paper-writer,research-explorer}/` |
| `skills-core/` 声明为领域/工具检查（13 个目录，6 个只有占位文件） | `skills-inventory.md` §3、`skills-core/*/` |
| `skills-office/` 含 docx / pdf / pptx / xlsx 四套 office 技能 | `skills-office/{docx,pdf,pptx,xlsx}/` |
| `skills-agent-browser/` 含 1 个浏览器技能 | `skills-agent-browser/open-science-browser/SKILL.md` |
| `skills/` 与 `skills-office/` 各自带一个提交标记文件 | `skills/.commit`、`skills-office/.commit` |

## 2. 技能目录与 `SKILL.md` 在场情况

| 结构声明 | 包内相对路径 |
| --- | --- |
| `skills-core/` 共 13 个技能目录 | `skills-core/bibliometric-analysis/`、`citation-reviewer/`、`domain-check/`、`figure-provenance/`、`large-file/`、`literature-review/`、`modal-run/`、`paper-to-report/`、`publication-figures/`、`remote-compute/`、`reproducible-research/`、`stats-integrity/`、`traceability-review/` |
| 其中 7 个技能带 `SKILL.md` | `skills-core/domain-check/SKILL.md`、`skills-core/large-file/SKILL.md`、`skills-core/modal-run/SKILL.md`、`skills-core/publication-figures/SKILL.md`、`skills-core/remote-compute/SKILL.md`、`skills-core/stats-integrity/SKILL.md`、`skills-core/traceability-review/SKILL.md` |
| 其余 6 个只有 `.gitkeep` 占位 | `skills-core/bibliometric-analysis/.gitkeep`、`skills-core/citation-reviewer/.gitkeep`、`skills-core/figure-provenance/.gitkeep`、`skills-core/literature-review/.gitkeep`、`skills-core/paper-to-report/.gitkeep`、`skills-core/reproducible-research/.gitkeep` |
| 全包 `SKILL.md` 共 19 份 | `find . -name SKILL.md` 计数（7 core + 7 skills + 4 office + 1 agent-browser） |

## 3. `SKILL.md` frontmatter 键（19 份全扫）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 7 份 core 技能的 frontmatter 键均为 `name` + `description` | `skills-core/*/SKILL.md`（7 份） |
| 7 份主流水线技能的 frontmatter 键均为 `name` + `description` | `skills/ai4s-agent/SKILL.md`、`skills/experiment-suite/SKILL.md`、`skills/integrity-auditor/SKILL.md`、`skills/literature-survey/SKILL.md`、`skills/mindmap-render/SKILL.md`、`skills/paper-writer/SKILL.md`、`skills/research-explorer/SKILL.md` |
| 4 份 office 技能为 `name` + `description` + `license` | `skills-office/docx/SKILL.md`、`skills-office/pdf/SKILL.md`、`skills-office/pptx/SKILL.md`、`skills-office/xlsx/SKILL.md` |
| 唯一带 `allowed-tools` 键的是浏览器技能 | `skills-agent-browser/open-science-browser/SKILL.md` |
| **未见于结构**：frontmatter 中没有迭代/预算/停止条件类键（扫描面 = 上述 19 份 `SKILL.md` 的 frontmatter 键） | 同上 19 份 |

## 4. `references/` 小节标题

### 4.1 `skills/experiment-suite/references/`（10 份）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 00 增量执行：`The three invariants` / `Recovery — when a session resumes mid-task` / `Checkpoint files` / `Sanity check before delivery` | `skills/experiment-suite/references/00-incremental-execution.md` |
| 01 设计深度：`Research question and hypothesis` / `Datasets` / `Baselines` / `Metrics` / `Protocol` / `Ablations` / `Risk and limitations` | `skills/experiment-suite/references/01-design-depth.md` |
| 01a 数据契约：`Required file` / `Split protocol` / `When a run may be called measured` | `skills/experiment-suite/references/01a-data-contract.md` |
| 02 代码骨架质量：`Required modules and their shape` / `Testability` | `skills/experiment-suite/references/02-code-quality.md` |
| 03 结果协议：`Required schema` / `Provenance discipline` / `Multi-seed rule` | `skills/experiment-suite/references/03-results-protocol.md` |
| 04 出版级图：`Publication-medium gate` / `Required figure families` / `Export policy` | `skills/experiment-suite/references/04-publication-figures.md` |
| 04a 图契约：`Required working note` / `Figure archetypes` | `skills/experiment-suite/references/04a-figure-contract.md` |
| 04b 图 QA：`Export bundle` / `Minimum QA checklist` | `skills/experiment-suite/references/04b-figure-qa.md` |
| 05 报告结构：`Required structure`（8 小节，含 `Reproduction`）/ `Length guidance` | `skills/experiment-suite/references/05-report-structure.md` |
| 06 质量门：`Hard gates (must pass)`（`G1`…`G8`）/ `Soft gates (should pass)`（`S1`、`S2`） | `skills/experiment-suite/references/06-quality-gate.md` |

### 4.2 `skills/integrity-auditor/references/`（8 份）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 00 增量执行：`The three invariants` / `Finding ID convention` / `Recovery` | `skills/integrity-auditor/references/00-incremental-execution.md` |
| 01 图像证据：`The four checks` / `Recording format` | `skills/integrity-auditor/references/01-image-evidence.md` |
| 02 数值证据：`The four checks` | `skills/integrity-auditor/references/02-numerical-evidence.md` |
| 02a 补充材料获取 | `skills/integrity-auditor/references/02a-supplement-acquisition.md` |
| 02b ML 论文算术复核 | `skills/integrity-auditor/references/02b-ml-paper-arithmetic.md` |
| 03 逻辑证据：`The compression rule` / `The five checks` | `skills/integrity-auditor/references/03-logical-evidence.md` |
| 04 证据分级：`The four levels` / `Severity is not vote count` | `skills/integrity-auditor/references/04-evidence-grading.md` |
| 05 质量门：`Hard gates (must pass)` / `Soft gates (should pass)` | `skills/integrity-auditor/references/05-quality-gate.md` |

### 4.3 `skills/literature-survey/references/`（6 份）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 00 增量执行：`The three invariants` / `Batch sizes that work` / **`Bibliography expansion — incremental loop`** / `Section drafting — one section per turn` / `Checkpoint files` / `Atomic write rule` | `skills/literature-survey/references/00-incremental-execution.md` |
| 01 文献扩展 | `skills/literature-survey/references/01-bibliography-expansion.md` |
| 02 综述图 | `skills/literature-survey/references/02-survey-figures.md` |
| 03 章节手册 | `skills/literature-survey/references/03-survey-section-playbook.md` |
| 04 排版纪律 | `skills/literature-survey/references/04-layout-discipline.md` |
| 05 质量门：`Hard gates (must pass)` | `skills/literature-survey/references/05-quality-gate.md` |

### 4.4 `skills/paper-writer/references/`（7 份，00–06 连续）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 00 增量执行：`The three invariants` / `Bibliography expansion — incremental loop` / `Section drafting — one section per turn` / `Recovery` | `skills/paper-writer/references/00-incremental-execution.md` |
| 01 文献扩展：`The non-negotiable rule` / `Anti-patterns` | `skills/paper-writer/references/01-bibliography-expansion.md` |
| 02 出版级图：`Family 1 — Architecture / pipeline diagrams (TikZ)` / `Family 2 — Quantitative plots (matplotlib publication style)` | `skills/paper-writer/references/02-figures-publication-grade.md` |
| 03 章节手册：Abstract / Introduction / Related Work / Method / Experimental Setup / Results / Conclusion 各一节 | `skills/paper-writer/references/03-section-playbook.md` |
| 04 排版纪律：`Tables` / `Figures` / `Cross-references` / `Verification commands` | `skills/paper-writer/references/04-layout-discipline.md` |
| 05 质量门：`Hard gates (must pass)` | `skills/paper-writer/references/05-quality-gate.md` |
| 06 实验溯源：`Provenance categories` / `What the disclosure footnote must say` | `skills/paper-writer/references/06-experiment-provenance.md` |

## 5. `integrity-auditor/forensics_tools/` 脚本名

| 结构声明 | 包内相对路径 |
| --- | --- |
| 取证脚本目录：7 个脚本 + 工具说明 + 依赖清单 + 双语地名词表 | `skills/integrity-auditor/forensics_tools/` |
| 6 个取证脚本 | `skills/integrity-auditor/forensics_tools/channel_check.py`、`skills/integrity-auditor/forensics_tools/decimal_match.py`、`skills/integrity-auditor/forensics_tools/image_dup.py`、`skills/integrity-auditor/forensics_tools/image_dup_orb.py`、`skills/integrity-auditor/forensics_tools/magnitude_consistency.py`、`skills/integrity-auditor/forensics_tools/panel_split.py` |
| 1 个 XLSX 聚合一致性脚本 | `skills/integrity-auditor/forensics_tools/xlsx_aggregate_consistency.py` |
| 1 份工具说明与 1 份依赖清单、1 份双语地名词表 | `skills/integrity-auditor/forensics_tools/README.md`、`requirements.txt`、`bilingual_cn_geography.json` |

## 6. 结构层归纳（只来自上述路径，不作实现推断）

| 结构声明 | 包内相对路径 |
| --- | --- |
| 「增量执行」是四套主技能共有的方法文件（同名 `00-incremental-execution.md`），其标题措辞在四份之间不同 | `skills/{experiment-suite,integrity-auditor,literature-survey,paper-writer}/references/00-incremental-execution.md` |
| 「质量门」是四套主技能共有的自检文件，标题统一为 `… Quality Gate — Self-Check Before Delivery` | `skills/{experiment-suite,integrity-auditor,literature-survey,paper-writer}/references/0{5,6}-quality-gate.md` |
| 每个主技能 `SKILL.md` 的二级结构含 `Overview` / `When to Use` / `When NOT to Use` / `Workflow` / `Cross-skill data flow (path convention)` / `Important rules` | `skills/experiment-suite/SKILL.md`、`skills/integrity-auditor/SKILL.md`（另 5 份同名键，见 §3） |
| 技能间以路径约定交接（`Cross-skill data flow (path convention)`） | `skills/experiment-suite/SKILL.md`、`skills/integrity-auditor/SKILL.md` |
| **未见于结构**：没有任何 run 级状态存储、事件名或预算条目对应的文件（扫描面 = 包目录树 + 19 份 `SKILL.md` 键 + 全部 `references/` 标题） | 同上扫描面 |
