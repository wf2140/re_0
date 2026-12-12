# evals/ · Agent 评估框架

对「智能电商数据分析助手」做端到端业务正确性评估：给 Agent 一批问题，采集它的 SQL 与回答，再和标准答案逐题比对。

和 `tests/` 的分工：

| 目录 | 测什么 | 依赖 | 耗时 |
| --- | --- | --- | --- |
| `tests/` | 函数级单元测试 | 无（纯内存） | 约 5 秒，39 项 |
| `evals/` | 端到端业务正确性 | MySQL + 大模型 API + Redis | 一轮 12 题约 1 分钟 |

`tests/` 必须保持离线可跑，不要把需要数据库的东西塞进去。

---

## 目录

```
evals/
├── evalkit/              判分内核（与组别无关，可复用）
│   ├── models.py         ResultSet / ItemVerdict
│   ├── db.py             多语句 SQL 逐条执行
│   ├── checks.py         判定原语：scalar / multi_scalar / name_value / rows_sum / mapping / top_n
│   └── runner.py         score_group：读→执行→判定→汇总→落盘 + 基准日守卫
├── b_group/              B 组：12 道基础业务查询
│   ├── questions.py      题目文本
│   ├── run.py            跑题采集原始记录
│   ├── score.py          12 行判定声明
│   └── gold_frozen_2026-12-12.json   冻结标准答案
└── out/                  原始记录与判分结果（git 忽略）
```

---

## 怎么跑

```powershell
# 1) 跑一轮，采集原始记录（会先清这 12 题的 Redis 缓存）
.venv\Scripts\python.exe -m evals.b_group.run r6

# 2) 判分（不传参数默认判 out/b_group_raw.json）
.venv\Scripts\python.exe -m evals.b_group.score
.venv\Scripts\python.exe -m evals.b_group.score b_group_raw_r6.json
```

跑题前确认 MySQL 与 Redis 可用；Redis 挂了不会中断，只是全程降级、每题慢 25 秒左右。

---

## 判定原语

组别脚本只声明「这道题怎么算对」，不写判定逻辑。

| 原语 | 语义 | 用在 |
| --- | --- | --- |
| `scalar` | 取单值，按类型转换后比，可带容差 | B01/B02/B03/B10 |
| `multi_scalar` | 多个结果集按顺序逐个比 | B04 |
| `name_value` | 名称 + 数值双匹配 | B05/B06/B07 |
| `rows_sum` | 行数 + 合计，可选「拒绝单值冒充明细」 | B08/B09/B12 |
| `mapping` | 行转字典整体相等 | B11 |
| `top_n` | 有序/无序 Top-N 列表比对 | 待 C 组启用 |

结构检查是规则表 `(JSON 键名, 显示名, 判断函数)`，JSON 键名是对外契约，不要改。

---

## 标准答案为什么是冻结的

`order_date` 的口径是「到昨天为止 30 个自然日」：

```sql
order_date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY) AND order_date < CURDATE()
```

标准答案依赖今天几号。同一套 SQL，12-11 算出 11,389,115.72，12-12 算出 11,618,278.97，差 2%，B06 的头名销量从 37 变 41。

所以：

- **评估用冻结快照**：`gold_frozen_2026-12-12.json`，含 `base_date`、窗口起止、逐题答案
- **判分前校验基准日**：原始记录的运行日期与 gold 的 `base_date` 不一致，直接报错，不静默算出一个错分

要开新一轮评估，先用当日数据重新生成 gold 快照，再跑。

---

## 一条纪律

评估脚本致错过两次，都是同一个毛病——路径写死：

1. 判分脚本读死 `b_group_raw.json`，把 r4 的 11/12 报成 12/12
2. 判分明细固定写 `score_v3.json`，五轮跑完只剩最后一份

现在的三道防线：

- 输入文件必须显式传，不留默认路径兜底
- 输出名从输入名派生 `score_{stem}.json`
- 基准日不一致直接拒绝判分

---

## 加一个新组别

1. 复制 `b_group/` 成 `c_group/`，改 `questions.py`
2. 用当日数据生成新的 gold 快照
3. 在 `score.py` 里写题目声明
4. 口径不同的结构检查规则，从组别脚本传给 `score_group`
