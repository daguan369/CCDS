"""
CCDS 芯片自动研发系统 — FastAPI后端

端点:
  GET  /api/health             健康检查
  POST /api/design              提交Verilog设计
  GET  /api/design/{id}/status  查询设计状态
  GET  /api/design/{id}/gds     下载GDSII
  GET  /api/design/{id}/report  查看签核报告
  GET  /api/stdcell             标准单元库信息
  GET  /ui                      前端界面
"""
import sys, os, json, time, uuid, threading
_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BASE)
sys.path.insert(0, os.path.join(_BASE, 'core'))
sys.path.insert(0, os.path.join(_BASE, 'pdk'))

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import numpy as np

from edf_verilog_parser import VerilogParser
from edf_preprocess import expand_verilog
from edf_solver import EDFCrystallizationEngine, SolverConfig
from edf_foundry_gds import FoundryGDSWriter
from edf_logic import EDLogicOptimizer
from edf_stdcell import StdCellLibrary
from edf_signoff import (EDFTimingEngine, EDFPowerEngine, EDFDRCEngine,
                         EDFLVSEngine, SignoffReport)
from edf_netlist import J, Y0
from sky130_pdk import M1_LAYER

app = FastAPI(title="CCDS — 芯片自动研发系统")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

# 设计任务存储
_designs: dict = {}
_lock = threading.Lock()


class DesignStatus:
    def __init__(self, did: str, name: str):
        self.id = did
        self.name = name
        self.status = "pending"  # pending/running/done/failed
        self.progress = 0
        self.cells = 0
        self.nets = 0
        self.edf = 0.0
        self.timing_wns = 0.0
        self.power_mw = 0.0
        self.converged = False
        self.all_pass = False
        self.time_s = 0.0
        self.gds_path = ""
        self.report_path = ""
        self.error = ""

    def to_dict(self):
        return {k: v for k, v in self.__dict__.items() if not k.startswith('_')}


def _run_design_async(ds: DesignStatus, verilog: str):
    """后台运行设计"""
    try:
        ds.status = "running"
        ds.progress = 10

        # 预处理
        ds.progress = 20
        src = expand_verilog(verilog)

        # 解析
        parser = VerilogParser()
        module = parser.parse(src)
        netlist = parser.to_edf_netlist(module)
        ds.cells = len(netlist['cells'])
        ds.nets = len(netlist['nets'])
        ds.progress = 40

        # 结晶
        config = SolverConfig(grid_size=256 if ds.cells < 100 else 512,
                             max_iter=10000, convergence_threshold=1e-4,
                             verbose=False)
        engine = EDFCrystallizationEngine(config)
        result = engine.crystallize(netlist)
        ds.edf = result['edf_final']
        ds.converged = result['converged']
        ds.progress = 70

        # 签核
        timing = EDFTimingEngine(2000)
        timing.build_timing_graph(netlist, result.get('cell_positions', {}),
                                  result.get('timing_report', {}))
        timing.analyze_setup()
        ds.timing_wns = timing.wns

        power = EDFPowerEngine(1.8, 500)
        pwr = power.analyze(netlist)
        ds.power_mw = pwr['total_power_mw']

        drc = EDFDRCEngine()
        drc_res = drc.check_layout({M1_LAYER: [(0, 0, 100, 3.33)]})

        lvs = EDFLVSEngine()
        lvs_res = lvs.check(netlist, {M1_LAYER: [(0, 0, 100, 3.33)]},
                           result.get('cell_positions'))

        ds.all_pass = (len(timing.violations) == 0 and drc_res['clean']
                      and lvs_res['passed'])
        ds.progress = 85

        # GDSII
        out_dir = os.path.join(os.path.dirname(__file__), '..',
                              'outputs', ds.id)
        os.makedirs(out_dir, exist_ok=True)
        writer = FoundryGDSWriter("sky130")
        gds_path = writer.write(result, os.path.join(out_dir, f"{ds.name}.gds"),
                               ds.name.upper(),
                               num_io=max(4, len(module.ports) * 2))
        ds.gds_path = gds_path
        ds.progress = 95

        # 签核报告
        report = SignoffReport(ds.name)
        report.timing_result = {'wns': timing.wns, 'tns': timing.tns,
                                'passed': len(timing.violations) == 0}
        report.power_result = pwr
        report.drc_result = drc_res
        report.lvs_result = lvs_res
        report_path = os.path.join(out_dir, f"{ds.name}_signoff.txt")
        report.generate(os.path.dirname(report_path))
        ds.report_path = report_path

        ds.status = "done"
        ds.progress = 100

    except Exception as e:
        ds.status = "failed"
        ds.error = str(e)


# ================================================================
# API
# ================================================================
@app.get("/api/health")
def health():
    return {"status": "ok", "j": J, "y0": Y0, "gpu": False,
            "designs": len(_designs)}


@app.post("/api/design")
async def create_design(file: UploadFile = File(None), verilog: str = Form("")):
    """提交新设计"""
    content = verilog
    if file:
        content = (await file.read()).decode('utf-8', errors='replace')

    if not content.strip():
        raise HTTPException(400, "需要提供Verilog源码")

    did = uuid.uuid4().hex[:12]
    name = file.filename.rsplit('.', 1)[0] if file else f"design_{did[:6]}"
    ds = DesignStatus(did, name)
    with _lock:
        _designs[did] = ds

    thread = threading.Thread(target=_run_design_async, args=(ds, content))
    thread.start()

    return {"design_id": did, "name": name, "status": "pending"}


@app.get("/api/design/{did}/status")
def design_status(did: str):
    ds = _designs.get(did)
    if not ds:
        raise HTTPException(404, "设计不存在")
    return ds.to_dict()


@app.get("/api/design/{did}/gds")
def download_gds(did: str):
    ds = _designs.get(did)
    if not ds or not ds.gds_path:
        raise HTTPException(404, "GDSII未生成")
    return FileResponse(ds.gds_path, filename=f"{ds.name}.gds",
                       media_type="application/octet-stream")


@app.get("/api/design/{did}/report")
def view_report(did: str):
    ds = _designs.get(did)
    if not ds or not ds.report_path:
        raise HTTPException(404, "报告未生成")
    return FileResponse(ds.report_path, media_type="text/plain; charset=utf-8")


@app.get("/api/stdcell")
def stdcell_info():
    lib = StdCellLibrary()
    stats = lib.get_stats()
    return {"count": stats['total_cells'], "categories": stats,
            "process": "SkyWater 130nm"}


@app.get("/api/projects")
def list_projects():
    out_dir = os.path.join(os.path.dirname(__file__), '..', 'outputs')
    projects = []
    if os.path.exists(out_dir):
        for name in os.listdir(out_dir):
            p = os.path.join(out_dir, name)
            if os.path.isdir(p):
                gds = [f for f in os.listdir(p) if f.endswith('.gds')]
                projects.append({
                    'name': name,
                    'gds_count': len(gds),
                    'gds_files': gds[:3],
                    'modified': time.ctime(os.path.getmtime(p)),
                })
    return projects


# ================================================================
# 前端
# ================================================================
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), '..', 'frontend')

@app.get("/ui")
def ui():
    idx = os.path.join(FRONTEND_DIR, 'index.html')
    if os.path.exists(idx):
        return FileResponse(idx, media_type="text/html; charset=utf-8")
    return HTMLResponse("<h1>前端文件不存在</h1>", status_code=404)


if __name__ == '__main__':
    import uvicorn
    print(f"CCDS API 启动: http://localhost:8890/ui")
    uvicorn.run(app, host="0.0.0.0", port=8890, log_level="info")
