---
name: sf6-jp-combo-finder
description: 街霸6 JP角色综合助手。当用户提到"JP连段"、"JP combo"、"街霸6 JP"、"更新JP数据"、"JP招式帧数"、"JP招式数据"、"JP机制"等关键词时触发。支持连段搜索、数据更新、招式/机制数据查询三大功能。
---

# SF6 JP Combo Finder

## 1. Skill 文件结构

本 Skill 为自包含结构，所有依赖文件均位于 Skill 目录内：

```
.claude/skills/sf6-jp-combo-finder/
├── SKILL.md                                    # 本文件（入口规范）
├── scripts/
│   ├── JP_combo_find.py                        # 连段搜索脚本（交互式 CLI）
│   ├── scrapling_jp_data.py                    # wiki 数据解析脚本
│   └── generate_connecting_moves.py            # 连接表生成脚本
├── data/
│   ├── JP-data.csv                             # JP 招式 frame data
│   ├── JP-special-connect.csv                  # 特殊连接修正表
│   ├── JP-generated_connecting_moves.csv       # 一般命中连接表
│   └── JP-generated_connecting_from_counter_moves.csv  # Counter/Punish Counter 连接表
└── JP_combo_find.txt                           # 连段搜索运行时输出（自动生成）
```

**路径规范**：
- 脚本执行命令：`python scripts/<script_name>.py`
- 数据读取路径：`data/<file_name>.csv`
- **禁止**假设文件存在于当前工作目录之外。

---

## 2. 全局执行规范

### 2.1 工作目录检查

执行任何本地脚本或读取数据前，**必须**确认当前工作目录为 `sf6-jp-combo-finder` 根目录，且存在以下关键文件：
- `scripts/JP_combo_find.py`
- `data/JP-data.csv`
- `data/JP-generated_connecting_moves.csv`

**若文件缺失**：立即停止执行，向用户报告"缺少必要的本地数据文件，请确认当前在 sf6-jp-combo-finder 目录下"，不得静默继续或切换到其他目录猜测。

### 2.2 招式名称转换规范

用户在自然语言中使用的招式俗称，必须在传给脚本或查询数据前转换为内部标准名称。

| 用户说法 | 内部名称 | 说明 |
|---------|---------|------|
| 轻拳 / 轻拳 | `LP` / `5LP` / `2LP` | 根据上下文推断方向 |
| 中拳 | `MP` / `5MP` / `2MP` | 根据上下文推断方向 |
| 重拳 | `HP` / `5HP` / `2HP` | 根据上下文推断方向 |
| 轻脚 | `LK` / `5LK` / `2LK` | 根据上下文推断方向 |
| 中脚 | `MK` / `5MK` / `2MK` | 根据上下文推断方向 |
| 重脚 | `HK` / `5HK` / `2HK` | 根据上下文推断方向 |
| 站立 / 无方向 | 前缀 `5` | 如站立重拳 = `5HP` |
| 蹲下 | 前缀 `2` | 如下蹲中拳 = `2MP` |
| 前跳 | 前缀 `j.` | 如前跳重拳 = `j.HP` |
| 裂隙 | `214P` / `214PP` | 普通 / OD 裂隙 |
| 传送 | `236P` / `236PP` / `236K` / `236KK` | |
| 绿冲 | `MPMK~66` 或 "绿冲" | 连段中通常写为 `MPMK or 66` |
| 超杀1 / SA1 | `236236P` | **必须转换**，脚本不认 `SA1` |
| 超杀2 / SA2 | `214214K` | **必须转换** |
| 超杀3 / SA3 | `236236K` | **必须转换** |

**输入容错**：
- `23626k` → `236236K`
- `SA1` / `sa1` → `236236P`
- `SA2` / `sa2` → `214214K`
- `SA3` / `sa3` → `236236K`

### 2.3 AskUserQuestion 使用规范

- **每个问题最多 4 个选项**（含"其他"输入框）。
- 所有选项必须互斥，标签简洁（1-5 字），描述清晰。
- 对于可输入数字的参数，必须提供"使用默认值"的快捷选项，不得以输入框作为唯一选项。
- **只有用户明确在自然语言中提到过的参数，才能跳过对应问题；所有未提及的参数必须提问，不得静默默认填充。**

### 2.4 Bash 调用规范

- `JP_combo_find.py` 是交互式程序，**禁止直接传命令行参数**，必须使用 `echo -e` 管道输入。
- 命令示例：
  ```bash
  echo -e "1\n2MP\n1\n4\n1\n3\n6\n236236P\n\n3\n\n\n" | python scripts/JP_combo_find.py
  ```
- 连段搜索脚本输出同时保存到 `JP_combo_find.txt`，执行后使用 `Read` 工具读取该文件获取结构化结果。

### 2.5 tavily_search 调用规范

**每次调用必须遵守以下规则**：

1. **角色锁定**：查询中必须包含 `"JP Street Fighter 6"` 或 `"JP SF6"`。
2. **禁止混淆**：严禁搜索其他格斗游戏（Tekken、Guilty Gear、King of Fighters）或其他街霸版本（SF5、SFIV、USF4）。
3. **域名优先级**：优先传入 `include_domains`：
   - `wiki.supercombo.gg`
   - `reddit.com`
   - `bilibili.com`
   - `youtube.com`
   - `streetfighter.com`
   - `ign.com`
4. **降级方案**：若 `tavily_search` 不支持 `include_domains`，则在 `query` 中使用 `site:` 语法（如 `"SF6 JP combo site:wiki.supercombo.gg OR site:reddit.com/r/StreetFighter"`）。

### 2.6 错误处理规范

| 场景 | 处理方式 |
|------|---------|
| 本地数据文件缺失 | 报告缺失文件名，停止执行，提示用户检查目录 |
| `JP-data.csv` 中找不到招式 | 如实告知，同时可调用 `tavily_search` 补充 |
| `tavily_search` 返回空结果 | 告知用户未找到网络补充信息，仅输出本地结果 |
| 用户输入非法招式名 | 提示常见命名对照，重新询问 |
| 脚本执行报错 | 输出错误信息，不猜测原因 |

---

## 3. 意图判断（决策树）

用户请求必须按以下严格顺序判定，**一旦匹配即停止**：

```
1. 用户是否提到"更新"、"刷新"、"从wiki"、"重新抓数据"？
   → 是：进入【数据更新流程】
   → 否：继续 2

2. 用户是否描述对战场景（命中、连段、combo、接什么、收尾、最大伤害）？
   → 是：进入【连段搜索流程】
   → 否：继续 3

3. 用户是否询问招式/机制的属性、帧数、启动帧、有利帧、防御姿态、取消类型、技巧、机制原理？
   → 是：进入【数据搜索流程】
   → 否：继续 4

4. 无法判断
   → 使用 AskUserQuestion：
      问题："你更希望我做什么？"
      选项：1) 搜索连段 / 2) 查询招式数据 / 3) 更新JP数据
```

**歧义处理**：
- 用户说"JP的裂隙" → 无对战场景描述 → 数据搜索
- 用户说"板边5MK命中接SA3" → 有对战场景 → 连段搜索
- 用户说"更新一下JP的数据" → 数据更新

---

## 4. 功能一：连段搜索

### 4.1 运行逻辑总览

```
Step 1: 推断/询问模式 (mode)
Step 2: 按 mode 逐项确认 11 个参数（AskUserQuestion）
Step 3: 参数汇总最终确认（AskUserQuestion）
Step 4: 用户确认后，并行执行：
        ├─ Bash: 运行 scripts/JP_combo_find.py
        └─ tavily_search: 搜索社区连段
Step 5: 读取 JP_combo_find.txt + 整合 tavily 结果
Step 6: 按统一模板输出
```

### 4.2 模式推断规则

| 用户描述 | 推断 mode |
|---------|----------|
| 提到"具体招式命中"（如"5HP命中"、"2MP counter"） | mode 1 |
| 只提到"X帧有利"，未提具体起手招式 | mode 2 |
| 什么都没提（如"最大连段"） | mode 3 |

**无法推断时提问**：
- 问题："请选择起始模式"
- 选项：
  1) 已命中某一招，以该招为起点
  2) 仅当前有利帧（不指定起手招式）
  3) 任意地面起手

### 4.3 12 步参数确认规范

**严格按此顺序执行，每步只有用户未明确提及才提问。**

**Step 1 — 模式** [1/2/3]
- 推断成功则跳过；否则提问（见 4.2）。

**Step 2 — 起手招式**（仅 mode 1）
- 用户未提及则提问：
  - 问题："当前已命中的招式是什么？（例如 2MP、5HP、236LP）"
  - 选项：提供输入框（不设置固定选项，直接让用户输入）
- **转换后存储**：如用户说"SA1"，内部存储为 `236236P`。

**Step 3 — 命中情况**（仅 mode 1）
- 用户未提及"普通/Counter/Punish Counter"则提问：
  - 问题："该招式的命中情况是？"
  - 选项：1) 普通 [默认] / 2) Counter / 3) Punish Counter
- 传递给脚本的值：`1` / `2` / `3`。

**Step 4 — 有利帧**（mode 1/2 时）
- 用户未提及具体数字则提问：
  - 问题："当前剩余有利帧是多少？"
  - 选项：
    1) 手动输入（请告诉我具体数字）
    2) 使用 JP-data 默认值（[招式名] [命中情况]命中为 +X）[注意：可能和实际情景不符]
- 若选 2，从 `data/JP-data.csv` 查询该招式的 `Hit Adv` 或 `Punish Adv`，并明确告知用户该默认值。

**Step 5 — 当前位置**
- 用户未提及则提问：
  - 问题："当前位置是？"
  - 选项：1) 板边 (board edge) / 2) 板中 (in the board) / 3) 任意 (-) [默认]
- 传递给脚本的值：`1` / `2` / `3`。

**Step 6 — Max Super**
- 用户未提及则提问：
  - 问题："最多可用 Super 数量？"
  - 选项：0 / 1 / 2 / 3 [默认]

**Step 7 — Max Drive**
- 用户未提及则提问：
  - 问题："最多可用 Drive 数量？"
  - 选项："使用默认 6 格 [默认]" / "其他（请告诉我具体数字 0-5）"

**Step 8 — 必须以哪一招收尾**
- **意图识别优先**：若用户描述中包含"最后接 XXX"、"以 XXX 收尾"、"接 XXX"、"想打到 XXX"，直接提取并转换为内部名称，跳过此问题。
- 未表达收尾意图时提问：
  - 问题："希望连段以哪一招收尾？"
  - 选项：
    1) 无特定要求 [默认]
    2) SA1 (236236P)
    3) SA2 (214214K)
    4) SA3 (236236K)
  - 同时提供输入框供用户输入"其他"
- 传递给脚本：直接回车（无）或内部招式名。

**Step 9 — 最低结束有利帧**
- 用户未提及则提问：
  - 问题："连段结束后是否有最低有利帧要求？"
  - 选项："无 [默认]" / "有（请告诉我具体数字）"
- 传递给脚本：直接回车（无）或数字。

**Step 10 — 初始裂隙**
- 用户未提及则提问：
  - 问题："搜索开始时场上是否已有裂隙？"
  - 选项：1) 普通裂隙 (214P) / 2) OD 裂隙 (214PP) / 3) 无 [默认]
- 传递给脚本的值：`1` / `2` / `3`。

**Step 11 — 裂隙已存在帧数**（仅当 Step 10 选择 1 或 2 时）
- 提问："裂隙已存在多少帧？"
- 选项："0 帧 [默认]" / "手动输入"

**Step 12 — 排除招式**
- 用户未提及则提问：
  - 问题："是否有不想使用的招式？"
  - 选项："没有 [默认]" / "有（请告诉我，多个用逗号分隔）"
- 传递给脚本：直接回车（无）或逗号分隔的招式名。

### 4.4 最终确认规范

所有 12 步参数收集完毕后，**必须**使用 `AskUserQuestion` 做最终确认：

- 问题："即将按以下条件搜索 JP 连段：起手=[X]，命中=[X]，有利帧=[X]，位置=[X]，Max Super=[X]，Max Drive=[X]，收尾=[X]，最低有利帧=[X]，裂隙=[X]，排除=[X]。"
- 选项：
  1) 确认，开始搜索
  2) 有修改（请在下方输入框告诉我需要改什么）

**用户选"确认"后，方可进入 Step 5（脚本+网络并行执行）。**
**用户选"有修改"时，解析其修改内容，调整对应参数后重新进行最终确认。**

### 4.5 脚本执行规范

用户确认后，构造 `echo` 管道输入并执行 Bash：

```bash
echo -e "{mode}\n{starter}\n{hit}\n{adv}\n{pos}\n{super}\n{drive}\n{ender}\n{min_adv}\n{portal}\n{portal_frames}\n{exclude}\n" | python scripts/JP_combo_find.py
```

**变量说明**：
- `mode`: 1/2/3
- `starter`: 起手招式（mode 1 时）
- `hit`: 1/2/3（mode 1 时），默认 1
- `adv`: 有利帧数字（mode 1/2 时）
- `pos`: 1/2/3，默认 3
- `super`: 0-3，默认 3
- `drive`: 0-6，默认 6
- `ender`: 内部招式名或空字符串
- `min_adv`: 数字或空字符串
- `portal`: 1/2/3，默认 3
- `portal_frames`: 数字或 0
- `exclude`: 逗号分隔招式名或空字符串

**注意**：空字符串对应的位置在 `echo` 中表现为两个 `\n` 之间的空段（即直接回车）。

执行后读取 `JP_combo_find.txt` 获取结果。

### 4.6 tavily 并行搜索规范

**与本地脚本在同一轮调用中并行执行。**

查询构造模板：
```
"JP Street Fighter 6 combo [起手招式] [命中情况] [位置] [收尾] [特殊机制]"
```

示例：
- `"Street Fighter 6 JP combo 2MP punish counter corner SA3 portal"`
- `"SF6 JP optimal midscreen drive rush combo"`
- `"JP 板边 2MP 裂隙 SA3 连段"`

### 4.7 结果整合输出模板

```markdown
【本地最优解（A*）】
[最优连段] (~X damage, Y super, Z drive) [位置]

【本地候选（Top 5）】
1. [连段1] (~X1 damage, ...)
   - 特点：[如资源更少/收尾安全/推板好]
2. [连段2]
...
5. [连段5]

【网络搜索补充】
- 社区推荐连段：[概述]
- 一致性分析：[本地与网络结果是否一致，差异原因]
- 适用建议："如果追求理论最高伤害，选 X；如果追求实战稳定，选 Y。"
```

---

## 5. 功能二：数据更新

### 5.1 运行逻辑总览

数据更新必须按以下**严格顺序**执行，每步成功后再进行下一步：

```
Step 1: 抓取 wiki 页面 → 保存为 JP-data.html
Step 2: 运行 scrapling_jp_data.py → 生成 data/JP-data.csv
Step 3: 运行 generate_connecting_moves.py → 生成连接表
Step 4: 向用户报告更新结果
```

### 5.2 步骤规范

**Step 1 — 抓取 wiki**
- 使用 `mcp__ScraplingServer__get` 或 `mcp__ScraplingServer__fetch` 获取：
  - URL: `https://wiki.supercombo.gg/w/Street_Fighter_6/JP/Frame_data#tabber-Properties`
- 将页面 HTML 保存到 Skill 根目录的 `JP-data.html`。

**Step 2 — 生成 JP-data.csv**
```bash
python scripts/scrapling_jp_data.py
```
- 该脚本读取 `JP-data.html`，输出 `data/JP-data.csv`。
- 执行后检查 `data/JP-data.csv` 是否存在且非空。

**Step 3 — 生成连接表**
```bash
python scripts/generate_connecting_moves.py
```
- 该脚本读取 `data/JP-data.csv` 和 `data/JP-special-connect.csv`。
- 输出：
  - `data/JP-generated_connecting_moves.csv`
  - `data/JP-generated_connecting_from_counter_moves.csv`
- 执行后检查上述两个文件是否存在且非空。

**Step 4 — 结果报告**
向用户报告每一步状态，例如：
- "wiki 页面抓取完成，已保存 JP-data.html"
- "JP-data.csv 生成完成，共 X 条招式记录"
- "连接表生成完成，普通起手 Y 条，Counter 起手 Z 条"
- "数据更新全部完成。"

---

## 6. 功能三：数据搜索

### 6.1 运行逻辑总览

```
Step 1: 提取用户询问的目标招式和查询维度
Step 2: 查询 data/JP-data.csv 获取本地 frame data
Step 3: 判断是否需要 tavily 网络搜索补充
Step 4: 若需要，并行调用 tavily_search
Step 5: 按模板整合输出
```

### 6.2 本地查询规范

**目标招式提取**：
- 从用户问题中识别招式名（如 `5HP`、`236LP`、`214P`）。
- 若用户未明确提及招式名，使用 `AskUserQuestion` 询问："你想查询哪个招式？"
- 将用户俗称按第 2.2 节规范转换为内部名称。

**数据读取**：
- 使用 `Read` 或 `Grep` 工具读取 `data/JP-data.csv`。
- 以 `input` 字段精确匹配目标招式。

**输出字段**（提取所有非空字段）：
- `Damage`：伤害
- `Startup`：启动帧
- `Active`：持续帧
- `Recovery`：收招帧
- `Total`：总帧数
- `Hit Adv`：命中有利帧
- `Block Adv`：防御有利帧
- `Guard`：防御姿态（LH=立防+中空段，L=下段）
- `Cancel`：取消类型（Chn=连锁，Sp=特殊技，SA=超杀）
- `Punish Adv`：确反有利帧
- `Invuln`：无敌帧
- `Dmg Scaling`：伤害缩放

### 6.3 网络搜索触发条件

**严格按以下规则判断**：

| 用户问题类型 | 是否调用 tavily_search |
|-------------|----------------------|
| 只询问纯数值/属性（如"5HP多少帧"、"236LP防御有利多少"） | **不调用** |
| 询问技巧、机制原理、策略、实战应用、版本差异、连段思路 | **必须调用** |
| 混合了上述两类（如"5HP怎么用"、"裂隙机制是什么"） | **必须调用** |

**若 JP-data.csv 中未找到该招式**：
- 如实告知用户"本地数据库中未找到该招式，可能是命名差异或数据尚未更新"
- **同时调用 tavily_search** 作为主要信息来源

### 6.4 tavily 查询规范

查询构造模板：
```
"Street Fighter 6 JP [招式名] [frame data/properties/mechanics/tips]"
```

示例：
- `"Street Fighter 6 JP 5HP frame data properties"`
- `"SF6 JP 236LP Departure Shadow mechanics tips"`
- `"JP 裂隙机制 使用技巧"`

### 6.5 结果整合输出模板

**情况 A：纯数据问题（仅本地查询）**
```markdown
【本地 Frame Data - 5HP】
- 伤害: 800
- 启动帧: 12
- 持续帧: 2
- 收招帧: 22
- 命中有利: +3
- 防御有利: -3
- 防御姿态: LH（立防+中空段）
- 可取消: 特殊技 / 超杀
- 确反有利: +25 Stagger
```

**情况 B：需要技巧/机制补充**
```markdown
【本地 Frame Data - 5HP】
- 伤害: 800
- 启动帧: 12
- 命中有利: +3
- ...（其他非空字段）

【网络补充】
[提取网络结果中的技巧、适用场景、常见误区、版本差异等]
```

**情况 C：本地未找到招式**
```markdown
本地数据库中未找到招式 [X]，可能是命名差异或数据尚未更新。

【网络补充】
[tavily 搜索结果]
```

---

## 7. JP 机制快速参考

**裂隙（Portal）**：
- `214P` 设置普通裂隙，持续 100 帧，过期后自动触发 `214P~214HP`
- `214PP` 设置 OD 裂隙，持续 70 帧，过期后自动触发 `214PP~214HP`
- 连段中可主动引爆裂隙（`214P~214HP`）

**绿冲（Drive Rush）**：
- `MPMK~66` 消耗 3 格 Drive（或 1 格如果已经在槽里）
- 绿冲后可接特定招式（`(After drive rush)` 变体）

**常用招式简称映射**（完整版）：

| 玩家说法 | 脚本名称 |
|---------|---------|
| 轻拳 | `LP` / `5LP` / `2LP` |
| 中拳 | `MP` / `5MP` / `2MP` |
| 重拳 | `HP` / `5HP` / `2HP` |
| 轻脚 | `LK` / `5LK` / `2LK` |
| 中脚 | `MK` / `5MK` / `2MK` |
| 重脚 | `HK` / `5HK` / `2HK` |
| 裂隙 | `214P`, `214PP` |
| 传送 | `236P`, `236PP`, `236K`, `236KK` |
| 超杀1 | `SA1` → `236236P` |
| 超杀2 | `SA2` → `214214K` |
| 超杀3 | `SA3` → `236236K` |

---

## 8. 执行检查清单（Checklist）

### 连段搜索前
- [ ] 已正确推断 mode（1/2/3）
- [ ] 所有未明确提及的参数已通过 AskUserQuestion 确认
- [ ] 招式名称已按规范转换为内部名称
- [ ] 已做最终确认且用户选择"确认，开始搜索"
- [ ] 当前目录存在 `scripts/JP_combo_find.py` 和 `data/JP-data.csv`

### 数据更新前
- [ ] 当前目录为 sf6-jp-combo-finder 根目录
- [ ] 网络连接可用（wiki.supercombo.gg 可访问）

### 数据搜索前
- [ ] 已提取目标招式并转换名称
- [ ] 已判断是否需要调用 tavily_search
- [ ] 当前目录存在 `data/JP-data.csv`
