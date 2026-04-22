# SF6 JP Combo Finder

街霸6（Street Fighter 6）JP 角色综合助手 Claude Skill。

支持 **连段搜索**、**数据更新**、**招式/机制数据查询** 三大功能。基于本地 frame data 和 A* / Beam Search 算法，结合网络搜索补充，为你提供 JP 连段方案与招式数据参考。

---

## 功能概览

| 功能 | 说明 |
|------|------|
| **连段搜索** | 根据对战场景（起手招式、有利帧、位置、资源限制等）计算连段方案 |
| **数据更新** | 从网络抓取最新 JP frame data，更新本地数据库 |
| **数据搜索** | 查询 JP 招式的帧数、性能、特性、机制技巧 |

---

## 文件结构

```
sf6-jp-combo-finder/
├── SKILL.md                                    # Claude Skill 入口规范
├── README.md                                   # 本文件
├── scripts/
│   ├── JP_combo_find.py                        # 连段搜索核心脚本（A* + Beam Search）
│   ├── scrapling_jp_data.py                    # Wiki 数据抓取与解析
│   └── generate_connecting_moves.py            # 连接表生成脚本
├── data/
│   ├── JP-data.csv                             # JP 招式 frame data
│   ├── JP-special-connect.csv                  # 特殊连接修正表
│   ├── JP-generated_connecting_moves.csv       # 一般命中连接表
│   └── JP-generated_connecting_from_counter_moves.csv  # Counter/Punish Counter 连接表
└── JP_combo_find.txt                           # 连段搜索运行时输出（自动生成）
```

---

## 环境要求

- Python 3.10+
- 依赖库：`scrapling`、`numpy`

---

## 使用方式

本 Skill 为 Claude Code 的自定义 Skill，安装后即可通过自然语言触发。

### 触发关键词

- **连段搜索**："JP 连段"、"JP combo"、"板边 5MK 命中"、"最大连段"
- **数据更新**："更新 JP 数据"、"刷新 frame data"、"从 wiki 更新"
- **数据搜索**："JP 招式帧数"、"JP 招式数据"、"JP 机制"、"5HP 多少帧"

---

## 技术说明

### 使用的 MCP 工具

本 Skill 在执行过程中会调用以下 MCP 服务：

- **tavily_search** — 用于连段搜索和数据搜索时的网络信息补充，搜索社区连段方案、招式技巧与机制讲解
- **scrapling**（MCP 获取工具）— 用于数据更新时抓取 wiki 页面的原始 HTML

### 关于连段搜索的局限性

`JP_combo_find.py` 目前仍存在一些逻辑缺陷和边界情况未完全覆盖：

- **缺少位移数据**：脚本仅依赖 frame data（帧数、有利帧、取消类型等）进行连接判定，未包含招式的水平/垂直位移信息。这导致部分依赖身位管理的连段无法被正确识别。
- **裂隙系统简化**：JP 的裂隙机制（Portal）涉及复杂的时序控制、自动引爆与手动引爆的切换、以及裂隙位置对连段可行性的影响。当前实现对这些细节做了较多简化，无法保证所有裂隙相关连段都被纳入搜索结果。
- **理论最优 ≠ 实战最优**：由于上述限制，脚本输出的"最优解"是基于现有数据的理论推算，部分结果可能在实战中因身位、版边距离或裂隙时机等因素无法稳定复现。

因此，建议将本地脚本的输出作为**参考基准**，结合网络搜索的社区实测连段进行综合判断。

---

## License

MIT
