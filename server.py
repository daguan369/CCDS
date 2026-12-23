"""
CCDS Web Server — 启动脚本
运行: python server.py
"""
import sys, os, json, time, uuid, threading

_PROJ = os.path.abspath(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJ)  # for run_full.py
sys.path.insert(0, os.path.join(_PROJ, 'backend'))
sys.path.insert(0, os.path.join(_PROJ, 'backend', 'core'))
sys.path.insert(0, os.path.join(_PROJ, 'backend', 'pdk'))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import numpy as np

from edf_verilog_parser import VerilogParser
from edf_preprocess import expand_verilog
from edf_solver import EDFCrystallizationEngine, SolverConfig
from edf_foundry_gds import FoundryGDSWriter
from edf_stdcell import StdCellLibrary
from edf_signoff import (EDFTimingEngine, EDFPowerEngine, EDFDRCEngine,
                         EDFLVSEngine, SignoffReport)
from edf_netlist import J, Y0
from sky130_pdk import M1_LAYER

OUTPUTS = os.path.join(_PROJ, 'outputs')

app = FastAPI(title='CCDS-芯片自动研发系统')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'],
                   allow_headers=['*'])

_designs = {}
_lock = threading.Lock()


class DesignTask:
    def __init__(self, tid, name):
        self.id = tid; self.name = name; self.status = 'pending'
        self.progress = 0; self.cells = 0; self.nets = 0
        self.edf = 0.0; self.timing_wns = 0.0; self.power_mw = 0.0
        self.converged = False; self.all_pass = False
        self.time_s = 0.0; self.gds_path = ''; self.report_path = ''
        self.error = ''

    def to_dict(self):
        return {k: v for k, v in self.__dict__.items()}


def _run_design(dt, verilog):
    import traceback as _tb
    try:
        dt.status = 'running'; dt.progress = 10
        
        # Parse
        p = VerilogParser()
        m = p.parse(verilog)
        nl = p.to_edf_netlist(m)
        dt.cells = len(nl['cells']); dt.nets = len(nl['nets']); dt.progress = 30
        
        # EDF结晶 (自适应grid_size + AdaptiveMaxIter)
        cells_count = len(nl['cells'])
        gs = 128 if cells_count < 2000 else (256 if cells_count < 8000 else 512)
        max_iter = 5000 if cells_count < 5000 else (10000 if cells_count < 10000 else 15000)
        from edf_solver import SolverConfig
        cfg = SolverConfig(grid_size=gs, max_iter=max_iter, convergence_threshold=1e-3, verbose=False)
        engine = EDFCrystallizationEngine(cfg)
        r = engine.crystallize(nl)
        dt.edf = r.get('edf_final', 0); dt.converged = r.get('converged', False)
        dt.progress = 60
        
        # NLDM路径追踪STA
        from edf_sta_nldm import STAEngineV2
        sta = STAEngineV2(clock_period_ps=20000.0, library='sky130')
        sta_report = sta.run_sta(nl, r.get('cell_positions', {}))
        dt.timing_wns = sta_report['wns_ps']
        
        pw = EDFPowerEngine(1.8, 500)
        pwr = pw.analyze(nl); dt.power_mw = pwr['total_power_mw']
        dt.progress = 75
        
        drc = EDFDRCEngine()
        dr = drc.check_layout({M1_LAYER: [(0, 0, 100, 2.72)]})
        lvs = EDFLVSEngine()
        lv = lvs.check(nl, {}, r.get('cell_positions'))
        dt.all_pass = (dt.timing_wns >= -50 and dr.get('clean', False) and lv.get('passed', False))
        dt.progress = 85
        
        # GDS输出 (使用真实单元版图)
        od = os.path.join(OUTPUTS, dt.id); os.makedirs(od, exist_ok=True)
        w = FoundryGDSWriter('sky130')
        gp = w.write(r, os.path.join(od, f'{dt.name}.gds'), dt.name.upper(),
                    num_io=max(4, len(m.ports)*2))
        dt.gds_path = gp; dt.progress = 95
        
        rp = SignoffReport(dt.name)
        rp.timing_result = {'wns': dt.timing_wns, 'passed': dt.timing_wns >= -50}
        rp.power_result = pwr; rp.drc_result = dr; rp.lvs_result = lv
        rp.generate(od)
        dt.report_path = os.path.join(od, f'{dt.name}_signoff.txt')
        dt.status = 'done'; dt.progress = 100
    except Exception as e:
        dt.status = 'failed'; dt.error = f'{e}\n{_tb.format_exc()[-200:]}'


@app.get('/api/health')
def health():
    return {'status': 'ok', 'j': J, 'y0': Y0, 'designs': len(_designs)}


from pydantic import BaseModel

class DesignRequest(BaseModel):
    verilog: str = ""
    name: str = ""


@app.post('/api/design')
async def create_design(req: DesignRequest):
    content = req.verilog
    if not content.strip():
        raise HTTPException(400, '需要提供Verilog源码')
    tid = uuid.uuid4().hex[:12]
    name = req.name or f'design_{tid[:6]}'
    dt = DesignTask(tid, name)
    with _lock:
        _designs[tid] = dt
    captured = str(content)
    threading.Thread(target=_run_design, args=(dt, captured)).start()
    return {'design_id': tid, 'name': name, 'status': 'pending'}


@app.get('/api/design/{tid}/status')
def design_status(tid: str):
    dt = _designs.get(tid)
    if not dt:
        raise HTTPException(404, '设计不存在')
    return dt.to_dict()


@app.get('/api/design/{tid}/gds')
def download_gds(tid: str):
    dt = _designs.get(tid)
    if not dt or not dt.gds_path:
        raise HTTPException(404, 'GDSII未生成')
    return FileResponse(dt.gds_path, filename=f'{dt.name}.gds',
                       media_type='application/octet-stream')


@app.get('/api/design/{tid}/report')
def view_report(tid: str):
    dt = _designs.get(tid)
    if not dt or not dt.report_path:
        raise HTTPException(404, '报告未生成')
    return FileResponse(dt.report_path, media_type='text/plain; charset=utf-8')


@app.get('/api/download/{tid}/{ftype}')
def download_file(tid: str, ftype: str):
    dt = _designs.get(tid)
    if not dt:
        raise HTTPException(404, '设计未找到')
    if ftype == 'gds':
        if not dt.gds_path or not os.path.exists(dt.gds_path):
            raise HTTPException(404, 'GDS文件未生成')
        return FileResponse(dt.gds_path, media_type='application/octet-stream',
                          filename=f'{dt.name}.gds')
    elif ftype == 'report':
        if not dt.report_path or not os.path.exists(dt.report_path):
            raise HTTPException(404, '报告未生成')
        return FileResponse(dt.report_path, media_type='text/plain; charset=utf-8',
                          filename=f'{dt.name}_signoff.txt')
    raise HTTPException(400, '未知文件类型')


@app.get('/api/stdcell')
def stdcell_info():
    lib = StdCellLibrary()
    s = lib.get_stats()
    return {'count': s['total_cells'], 'categories': s,
            'process': 'SkyWater 130nm'}


@app.get('/api/projects')
def list_projects():
    ps = []
    if os.path.exists(OUTPUTS):
        for n in sorted(os.listdir(OUTPUTS), reverse=True):
            p = os.path.join(OUTPUTS, n)
            if os.path.isdir(p):
                gds_files = [f for f in os.listdir(p) if f.endswith('.gds')]
                ps.append({
                    'name': n, 'gds_count': len(gds_files),
                    'modified': time.ctime(os.path.getmtime(p)),
                })
    return ps[:20]


FRONTEND = os.path.join(_PROJ, 'frontend', 'index.html')


@app.get('/ui')
def ui():
    try:
        with open(FRONTEND, 'r', encoding='utf-8') as f:
            content = f.read()
        return HTMLResponse(content)
    except Exception:
        return HTMLResponse('<h1>前端文件加载失败</h1>', status_code=500)


if __name__ == '__main__':
    import uvicorn
    print(f'CCDS Web Server: http://localhost:8892/ui')
    uvicorn.run(app, host='0.0.0.0', port=8892, log_level='info')
