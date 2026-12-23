# CCDS v40 — 芯片自动研发系统

> **⚠️ 开源状态与更正声明（2026-12-23 开源审核）**
> 本项目是**演示级 RTL→GDS 原型**，**不是可流片的 EDA 替代品**。
> - `validate.py` 的 8/8 只代表「24 个模块可运行」，不代表版图可制造；
> - 自建签核是简化模型（STA 取最长单 net、LVS 只比单元名集合、DRC 仅矩形规则），不是真 signoff；
> - 自建单元库 12/12 无接触孔、层 datatype 全 0、按官方 Sky130 规则 DRC 仅 1/12 通过；Foundry GDS 映射后 128 项违规；
> - `J=1.6065` 仅为经验参数 `j_eff`（√(2π)(e−1)/e ≈ 1.584491），不是物理常数；
> - 明文 API key 已移除（改环境变量 `DEEPSEEK_API_KEY`），**旧 key 已于 2026-12-23 吊销**；GDS 写入器坐标截断已修（1.38→1.379µm → 1.380µm）。
> 详细证据与合规替代见 [OPEN_SOURCE_AUDIT.md](OPEN_SOURCE_AUDIT.md) 与独立项目 `EEPAS_v2`。真正的物理版图/签核必须用官方 PDK 等价工具链。


基于 **j_eff=1.6065（历史经验参数，非物理常数）** 的 EDF 场启发式演示原型。
从 Verilog RTL → GDSII 的演示流程；自建签核与单元库为演示级简化模型，**不可直接流片**，真实流片请使用官方 PDK 工具链。

## 快速启动

```bash
# 1. 启动服务
cd 芯片自动研发系统
python server.py

# 2. 打开浏览器
http://localhost:8892/ui

# 3. 一键验收
python validate.py
```

## 一键设计

```python
from run_full import run_full_flow

result = run_full_flow(
    verilog_source='module my_chip(a,b,y); input a,b; output y; and g(y,a,b); endmodule',
    design_name='MY_CHIP'
)
# 生成 GDSII + DEF + SDC + LIB + LEF + 签核报告
```

## 项目结构

```
芯片自动研发系统/
├── server.py              # Web服务 (FastAPI + uvicorn :8892)
├── validate.py            # 一键验收测试
├── run_full.py            # CLI全流程入口
├── frontend/index.html    # Web前端 (22KB)
├── backend/
│   ├── core/              # 65个核心模块
│   │   ├── edf_solver.py           # EDF结晶引擎
│   │   ├── edf_verilog_parser.py   # Verilog解析器
│   │   ├── edf_stdcell.py          # 标准单元库
│   │   ├── edf_sky130_lib.py       # SkyWater 101单元
│   │   ├── edf_sta_nldm.py         # NLDM路径STA
│   │   ├── edf_node_agnostic.py    # 节点无关框架(11节点)
│   │   ├── edf_scalable_solver.py  # 百万门求解器
│   │   ├── edf_regression.py       # 回归测试
│   │   ├── edf_riscv_mini.py       # RISC-V CPU
│   │   ├── edf_tapeout_l3.py       # 流片包格式演示（非流片级）
│   │   ├── edf_gds_cells.py        # 演示 GDS 版图（非流片）
│   │   ├── edf_compare_ol.py       # vs OpenLane对标
│   │   └── ... (55+ more)
│   └── pdk/               # PDK适配器
│       ├── sky130_pdk.py           # SkyWater 130nm
│       └── asap7_pdk.py            # ASAP7 7nm
└── outputs/               # 运行时生成：GDSII/DEF/SDC/报告（不随发布包提供）
```

## 核心技术

| 能力 | 说明 |
|------|------|
| 零迭代闭合 | 1-pass vs 传统5-8轮 |
| 节点无关 | 130nm→1.5nm, Y₀自动缩放 |
| GPU就绪 | CuPy auto-detect, 6级规模剖面 |
| 演示GDS | 12 种单元示意版图（⚠️ 12/12 无接触孔、DRC 1/12，非可流片） |
| 工业对标 | SERV/DarkRISCV/PicoRV32（⚠️ 静态参考值，非本机 OpenLane 实测；
|           | 真实对标以 compare(..., ol_data=<实测>) 注入，见 edf_compare_ol.openlane_source） |
| 演示输出包 | GDSII+DEF+SDC+LIB+LEF+BSDL+UPF（⚠️ 仅格式演示，非流片级） |

## 验证数据

> ⚠️ 口径注记（M6.46 诚实化）：跨节点 125/125、回归 38/38 为开发期历史
> 快照，无独立复现脚本。**权威口径 = 实时运行 `python validate.py`
> （当前 8/8 通过：模块/Verilog/EDF结晶/GDS输出/签核链/基准/存储/模拟）。**

- 跨节点: **125/125 (100%)** — 11节点（历史快照）
- 回归: **38/38 (100%)** — 双库×19设计（历史快照）
- 规模: 50→5000 gates, 全部 EDF=1.0000（历史快照；`EDF=1.0` 为归一化恒等式，非收敛指标）
- CPU极限: 5000 gates/min

## 二次开发

```python
# CCDS核心API
from edf_solver import SolverConfig, EDFCrystallizationEngine
from edf_verilog_parser import VerilogParser
from edf_node_agnostic import NodeAgnosticPDK

# 解析Verilog
p = VerilogParser()
m = p.parse(verilog_source)
nl = p.to_edf_netlist(m)

# EDF结晶 (自动节点适配)
pdk = NodeAgnosticPDK('7nm')  # 130nm/22nm/7nm/3nm/1.5nm
cfg = SolverConfig(saturation_coeff=1.0/pdk.Y0)
eng = EDFCrystallizationEngine(cfg)
result = eng.crystallize(nl)

# 签核
from edf_signoff import EDFTimingEngine, EDFPowerEngine
# ...

# 生成GDSII
from edf_foundry_gds import FoundryGDSWriter
# ...
```

## 依赖

```
Python 3.10+ | NumPy | SciPy | FastAPI | uvicorn
可选: CuPy (GPU加速) | Matplotlib (可视化)
```

## 公开发布范围

本公开发布包只保留运行、验证与演示所需的代码、示例、前端、`DEPLOY.md` 与许可/说明；**不包含** `WHITEPAPER.md`、`CAPABILITIES.md`、`PROJECT.md`、`ROADMAP_POST_SILICON.md`、`M6.46-合规修复记录.md` 与 `outputs/`（历史/内部/生成物内容）。

## 许可

- **非商业许可**：**PolyForm Noncommercial License 1.0.0**（见 [LICENSE](LICENSE)）：个人学习/研究、教育机构、公益组织、公共科研机构、政府机构等非商业用途可免费使用、修改、分发（须随附许可文本与 `Required Notice`）。
- **商业用途需授权**：任何商业用途须事先取得版权持有人的书面商业授权，见 [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md)。
- 因限制商业使用，本许可属于「源码可用（source-available）」，不是 OSI 批准的开源许可。

---

*CCDS v40 | 演示级 RTL→GDS 原型 · 非流片 | 详见 OPEN_SOURCE_AUDIT.md*
