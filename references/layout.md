# 文件结构、迭代留痕与自进化

## 1. 分层目录职责（信息唯一归属，不重复抄写）

| 路径 | 职责 | 更新方式 |
|---|---|---|
| `AGENTS.md` | 项目不变的核心约束与全局 skill 引用（薄入口，不写轮次细节） | 仅规则级变更时改 |
| `docs/plans/STATUS.md` | **当前唯一现状快照**：主线版本、最新验证结论、阻塞项、下一步 | 每次里程碑/收口**覆盖旧态**；结束批次只留一句结论 + 证据链 |
| `docs/plans/INDEX.md` 与 `<plan>.md` | 有效计划与目标/预算/授权；首行写 `状态：有效` | 完成/废弃改首行为 `状态：已完成`/`已废弃`，移入 `archive/plans/{completed,deprecated}/` 并更新 `INDEX.md` |
| `docs/memory/project/decisions.md` | **不可变决策账本（回溯核心）**：定案结论、否决方案与替代链 | **只增不改（首行 `append-only`）**，按 `1. ` `2. ` 编号，永不重排 |
| `docs/memory/<scope>/MEMORY.md` | **触发式热记忆（自进化核心）**：跨轮可复用约定、打法与踩坑索引 | 按触发条件增删合并，受行数上限约束，防记忆腐化 |
| `docs/workflow-log.jsonl` | **流程与规范进化日志**：记录规则摩擦、空白、豁免与阶段总结 | **只增不改** JSONL，定期汇总反哺 `AGENTS.md`、热记忆或本 skill |
| `artifacts/`、`runs/`、`research/` | 原始证据、回执、实验记录与深度报告（只存一份在持久位置） | 文档只链接相对路径，不复制大段原文，不写本机绝对路径（`docs/guides/` 操作手册除外） |
| `archive/` | 历史归档：`plans/{completed,deprecated}`、`runs`、`results`、`scripts`、`agent-prompts`、`skills`、`tools`、`scratch-YYYYMMDD/`（含 README） | 移原文同步改引用；运行中路径不动 |

> **兼容既有项目**：若项目已约定决策、实验或结论入口（如 `docs/plans/DECISIONS.md`、`docs/findings.md`、`docs/EXPERIMENTS.md`），优先沿用其既有路径，不在同仓另建双轨文件。
>
> **三层规范单点归属**：个人全局规则只保留少量红线偏好；仓库 `AGENTS.md` 只写本仓特有路径、分支、环境与清理规矩；本 skill 只承载通用工程方法论。三层互引不抄写，避免占上下文与口径漂移。

## 2. 可回溯决策与热记忆格式（与 `check_layout.py` 对齐）

- **决策账本**（`docs/memory/project/decisions.md`，首行必须以 `append-only` 开头，超 100KB 时按阶段切分并保留原编号）：
  ```markdown
  append-only
  1. [YYYY-MM-DD] <决策结论>｜依据：<证据路径>｜范围：<适用范围>｜替代：<无 / 第 N 条>
  ```
- **热记忆索引**（`docs/memory/<scope>/MEMORY.md`，5 列必填，指向同目录分册 `conventions.md` / `recipes.md` / `history.md`；行数上限 `MEMORY.md <= 40`、分册 `<= 60`、合计 `<= 220`）：
  ```markdown
  | id | when | summary | pointer | evidence |
  | m01 | 改检索/装包时 | 简述一条可复用经验 | recipes.md#anchor | artifacts/xxx.md |
  ```
- **流程自进化日志**（`docs/workflow-log.jsonl`，`kind` 仅限 `rule_friction` / `rule_gap` / `rule_waived` / `stage_summary`）：
  ```json
  {"kind": "rule_friction", "date": "YYYY-MM-DD", "topic": "简题", "evidence": "路径或现象", "action": "建议调整"}
  ```

## 3. 迭代收口与自进化闭环（区分冲刺态与整理态）

排障中间过程留在运行日志与回执，不污染主文档。按节奏分两档留痕，避免高频实验期规则摩擦过高而形同虚设：

- **冲刺态（高频实验与密集迭代期，只维护 1～2 处）**：
  1. 阶段节点只覆盖刷新 `STATUS.md`（主线状态、最新结论、阻塞项、下一步）。
  2. 仅在定案、改口径或推翻过往结论时，向决策账本（既有 `DECISIONS.md` 或 `decisions.md`）追加 1 行带依据与替代关系的编号条目。
  3. 冲刺期不要求每轮同步热记忆和流程摩擦日志。
- **整理态（大阶段收口、发版或归档时统一做）**：
  1. **固化证据与归档计划**：确认原始输出与报告已在持久路径，不留散落临时文件；已完成/废弃计划移至 `archive/plans/` 并刷新 `INDEX.md`。
  2. **沉淀热记忆与流程日志**：把跨轮可复用经验或踩坑提炼进 `docs/memory/<scope>/MEMORY.md`（超限先合并或淘汰失效条）；把反复遇到的规范卡点或规则缺口记入 `docs/workflow-log.jsonl`，汇总反哺规范。

## 4. 布局门禁

改动目录、计划、记忆、链接或索引后运行：
`python3 ~/.agents/skills/engineering-implementation-and-project-management/scripts/check_layout.py --root .`
标准多仓工作区加 `--workspace-layout`；历史布局警告不构成擅自清理历史数据的授权。
