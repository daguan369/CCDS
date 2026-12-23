# 开源前审核报告（芯片自动研发系统 CCDS v40，2026-12-23）

## 结论

**有条件通过（演示级原型）**：可作为「RTL→GDS 教学/演示原型与前端界面」发布，许可证为 **PolyForm Noncommercial License 1.0.0**（商业用途需书面授权）；**不得宣称可流片或替代真实 EDA**。
已在 README/白皮书/能力报告/核心模块顶部加更正声明；安全问题已清除；GDS 写入器与输出路径已修；自带验收 8/8 通过。

## 本次修复

| # | 问题 | 修复 | 验证 |
|---|---|---|---|
| 1 | `backend/core/constants.py` 明文 DeepSeek API key | 改读环境变量 `DEEPSEEK_API_KEY`；旧 key 已由用户于 2026-12-23 在控制台吊销 | 全仓扫描 0 命中 |
| 2 | `backend/core/edf_gds.py` 坐标 `int(x/db_units)` 截断（1.38µm→1.379µm，−1nm） | 4 处改 `int(round(...))` | 重生成 1.38 精确；`validate.py` 通过 |
| 3 | `validate.py` 把 GDS/报告写到项目外 `../outputs/` | 改为项目内 `outputs/validate/`、`outputs/validation_report.json`（与 `.gitignore` 一致） | 重跑后文件位于项目内 |
| 4 | 自建签核被当作真 signoff | `edf_signoff.py`/`edf_solver.py`/`edf_foundry_gds.py`/`edf_gds_cells.py` 顶部加「演示级」声明；README/白皮书/能力报告加更正横幅 | — |
| 5 | `J=1.6065` 被称「介子常数」 | `constants.py` 注明仅为经验参数 `j_eff`；`√(2π)(e−1)/e≈1.584491` | — |
| 6 | 缺 LICENSE/.gitignore/requirements；README 底部原许可表述与发布冲突 | 改为 PolyForm Noncommercial License 1.0.0 + `COMMERCIAL_LICENSE.md` + `NOTICE`；`.gitignore`（忽略 `outputs/`、`__pycache__`）；`requirements.txt` | 本次复核通过 |

## 审核项与证据

| 项 | 结果 | 证据 |
|---|---|---|
| 密钥/令牌 | ✅ 已清除；旧 key 已吊销 | 全仓扫描 0 命中；旧 key 已由用户于 2026-12-23 在控制台吊销 |
| 个人路径 | ✅ 0 命中 | 全仓扫描无用户主目录、桌面等个人绝对路径 |
| 语法/导入 | ✅ `validate.py` 8/8 通过（24/24 模块） | 本次实测 |
| 语法编译 | ✅ `python -m compileall -q .` 退出码 0 | 本次实测 |
| 依赖 | ✅ `numpy`/`scipy`/`fastapi`/`uvicorn`/`httpx`（`requirements.txt`） | — |
| 文档诚实性 | ✅ 顶部声明 + 本报告；历史能力口径已标「非流片证据」 | — |
| 许可 | ✅ PolyForm Noncommercial License 1.0.0 + `COMMERCIAL_LICENSE.md` | `LICENSE`、`NOTICE` |
| 生成物 | ⚠️ `outputs/` 下 68 个历史 GDS 中 60 个为修复前旧写入器产物（UNITS 记录不合规），已 `.gitignore` 忽略，不随发布包提供；重新运行可生成合规文件 | `../EEPAS_v2/out/CLOSURE.md` 第 8 节 |

## 未改变的边界（如实声明）

- 单元库 12/12 无接触孔（`_add_contacts()` 从未调用）、层 datatype 全 0、按官方 Sky130 规则 DRC 仅 1/12 通过、Foundry GDS 映射后 128 项违规（见 `../EEPAS_v2/out/CCDS_CELL_AUDIT.md`、`CCDS_EDA_AUDIT.md`）。
- 自建 STA（取最长单 net 延迟×200ps/µm）、LVS（比单元名集合）、DRC（矩形规则）均为演示级简化模型。
- 12 个标准单元尺寸/结构与 Sky130 HD 不等价（INV_X1 宽 0.92 vs 1.38µm）。
- 若要生成可流片版图与签核：用 `../EEPAS_v2`（官方 Sky130 规则 DRC/LVS、规则驱动单元库、6 设计 RTL→GDS 闭环）或开源 OpenROAD/Yosys 流程。

## 验证命令

```bash
python validate.py                 # 期望 8/8
python -m compileall -q .          # 期望退出码 0
python -c "from backend.core.edf_gds import GDSWriter"  # 导入自检
```
