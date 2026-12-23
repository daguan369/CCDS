"""
CCDS Verilog解析器 — 从零自研，无外部依赖

支持Verilog-2001可综合子集:
  - module/endmodule
  - input/output/wire/reg
  - assign (连续赋值)
  - always @(posedge clk) (时序逻辑)
  - 门级原语: and/or/xor/nand/nor/not/buf
  - 运算符: & | ^ ~ + - * < > == != ?: {}
  - 数值: 8'b1010, 16'hFFFF, 32'd42

输出: EDF网表 (edf_netlist.py格式)
"""
import re
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field


@dataclass
class VerilogPort:
    name: str
    direction: str  # input/output/inout
    width: int = 1


@dataclass
class VerilogWire:
    name: str
    width: int = 1


@dataclass
class VerilogModule:
    name: str
    ports: List[VerilogPort] = field(default_factory=list)
    wires: Dict[str, VerilogWire] = field(default_factory=dict)
    assigns: List[str] = field(default_factory=list)
    always_blocks: List[str] = field(default_factory=list)
    gate_instances: List[Dict] = field(default_factory=list)
    instances: List[Dict] = field(default_factory=list)


class VerilogParser:
    """
    Verilog可综合子集解析器

    用法:
        parser = VerilogParser()
        module = parser.parse_file("adder.v")
        netlist = parser.to_edf_netlist(module)
    """

    def __init__(self):
        self._modules: Dict[str, VerilogModule] = {}

    def parse(self, source: str) -> VerilogModule:
        """解析Verilog源码 (v2: 支持generate块展开)"""
        # 移除注释
        source = re.sub(r'//.*$', '', source, flags=re.MULTILINE)
        source = re.sub(r'/\*.*?\*/', '', source, flags=re.DOTALL)

        # 展开generate块
        source = self._expand_generate(source)

        # 提取module
        mod_match = re.search(
            r'module\s+(\w+)\s*(?:#\s*\(.*?\)\s*)?\((.*?)\)\s*;(.*?)endmodule',
            source, re.DOTALL | re.IGNORECASE)

        if not mod_match:
            raise ValueError("无法解析module声明")

        name = mod_match.group(1)
        port_str = mod_match.group(2)
        body = mod_match.group(3)

        module = VerilogModule(name=name)

        # 解析端口
        module.ports = self._parse_ports(port_str)

        # 解析端口声明
        for port_decl in re.finditer(
                r'(input|output|inout)\s*(?:wire\s*)?(?:\[\s*(\d+)\s*:\s*(\d+)\s*\])?\s*([\w,\s]+)\s*;',
                body, re.IGNORECASE):
            direction = port_decl.group(1).lower()
            msb = int(port_decl.group(2)) if port_decl.group(2) else 0
            lsb = int(port_decl.group(3)) if port_decl.group(3) else 0
            names_str = port_decl.group(4)
            width = abs(msb - lsb) + 1

            for pname in re.findall(r'\w+', names_str):
                for p in module.ports:
                    if p.name == pname:
                        p.direction = direction
                        p.width = width
                        break

        # 解析wire声明 (支持多维数组)
        for wire_decl in re.finditer(
                r'(wire|reg)\s*(?:\[\s*(\d+)\s*:\s*(\d+)\s*\])?\s*([\w,\s\[\]\.]+?)\s*;',
                body, re.IGNORECASE):
            wtype = wire_decl.group(1).lower()
            msb = int(wire_decl.group(2)) if wire_decl.group(2) else 0
            lsb = int(wire_decl.group(3)) if wire_decl.group(3) else 0
            names_str = wire_decl.group(4)
            width = abs(msb - lsb) + 1

            for wname in re.findall(r'\w+', names_str):
                if wname not in module.wires and wname not in ('input','output','inout'):
                    module.wires[wname] = VerilogWire(name=wname, width=width)

        # 解析assign — 提取连线
        for assign_match in re.finditer(
                r'assign\s+(\w+(?:\[\d+\])?)\s*=\s*([^;]+)\s*;', body):
            module.assigns.append(assign_match.group(0).strip())
            lhs = assign_match.group(1)
            rhs = assign_match.group(2).strip()
            # 从assign提取连线: LHS=output_port, RHS涉及的wire=source
            lhs_clean = re.sub(r'\[\d+\]', '', lhs)
            rhs_wires = re.findall(r'\b([a-zA-Z]\w*)\b', rhs)
            for w in rhs_wires:
                if w not in module.wires and w not in [p.name for p in module.ports]:
                    module.wires[w] = VerilogWire(name=w)

        # 解析always块
        for always_match in re.finditer(
                r'always\s*@\s*\((.*?)\)\s*(.*?)(?=always\s*@|endmodule|$)',
                body, re.DOTALL):
            module.always_blocks.append(always_match.group(0).strip())

        # 解析模块实例化 (支持#()参数和完整端口映射)
        # 语法: module_type #(.PARAM(val)) inst_name (.port1(wire1), .port2(wire2), ...);
        inst_pattern = (
            r'(\w+)\s*'              # module_type
            r'(?:#\s*\([^)]*\))?\s*' # optional #(...)  (non-greedy for parens)
            r'(\w+)\s*'              # inst_name  
            r'\(\s*'                 # opening paren
            r'(.*?)'                 # connections (non-greedy)
            r'\s*\)\s*;'             # closing paren + semicolon
        )
        for inst_match in re.finditer(inst_pattern, body, re.DOTALL):
            mod_type = inst_match.group(1)
            inst_name = inst_match.group(2)
            conn_str = inst_match.group(3)
            conn_str = inst_match.group(3)

            # 跳过已知关键字
            if mod_type.lower() in ('module','endmodule','input','output','inout',
                                   'wire','reg','assign','always','begin','end',
                                   'if','else','case','generate','endgenerate',
                                   'genvar','for','parameter','localparam'):
                continue

            connections = self._parse_connections(conn_str)

            # 判断是门级还是模块实例
            gate_types = ['and','or','xor','nand','nor','not','buf',
                         'inv','xnor','aoi','oai','mux','dff','sdf',
                         'latch','clkbuf','icg']
            if mod_type.lower() in gate_types:
                module.gate_instances.append({
                    'type': mod_type, 'name': inst_name,
                    'connections': connections})
            else:
                module.instances.append({
                    'type': mod_type, 'name': inst_name,
                    'connections': connections})

        self._modules[name] = module
        return module

    def _expand_generate(self, source: str) -> str:
        """展开generate for循环"""
        # Step 1: 寻找generate...endgenerate块
        blocks = list(re.finditer(
            r'generate\s*\n(.*?)\n\s*endgenerate',
            source, re.DOTALL))

        for block in reversed(blocks):
            gen_body = block.group(1)
            expanded = gen_body

            # 找genvar声明
            genvar_var = None
            genvar_m = re.search(r'genvar\s+(\w+)\s*;', gen_body)
            if genvar_m:
                genvar_var = genvar_m.group(1)

            # 找for循环
            for_matches = list(re.finditer(
                r'for\s*\(\s*(\w+)\s*=\s*(\d+)\s*;\s*\1\s*<\s*(\d+)\s*;\s*\1\s*=\s*\1\s*\+\s*(\d+)\s*\)\s*'
                r'begin\s*(?::\s*\w+\s*)?\n(.*?)\n\s*end',
                gen_body, re.DOTALL))

            for fm in reversed(for_matches):
                var = fm.group(1)
                start = int(fm.group(2))
                end_val = int(fm.group(3))
                step = int(fm.group(4))
                inner_body = fm.group(5)

                # 展开内层循环
                result_parts = []
                for idx in range(start, end_val, step):
                    expanded_inner = inner_body.replace(var, str(idx))
                    # 也替换其他genvar引用
                    if genvar_var and genvar_var != var:
                        expanded_inner = expanded_inner.replace(genvar_var, str(idx))
                    result_parts.append(expanded_inner)

                expanded = gen_body[:fm.start()] + '\n'.join(result_parts) + gen_body[fm.end():]

            # 替换原始source中的generate块
            source = source[:block.start()] + '\n' + expanded + '\n' + source[block.end():]

        return source

    def parse_file(self, filepath: str) -> VerilogModule:
        """从文件解析"""
        with open(filepath, 'r', encoding='utf-8') as f:
            return self.parse(f.read())

    # ================================================================
    # 内部辅助
    # ================================================================
    def _parse_ports(self, port_str: str) -> List[VerilogPort]:
        ports = []
        for name in re.findall(r'\w+', port_str):
            if name not in ('input', 'output', 'inout', 'wire', 'reg'):
                ports.append(VerilogPort(name=name, direction='unknown'))
        return ports

    def _parse_connections(self, conn_str: str) -> List[Tuple[str, str]]:
        """解析实例连接（保留位选：a[0] 与 a[1] 是不同电气网络）。

        M6.46 修复：原用 \\w+ 提取信号名，位选 'a[0]'/'sum[1]' 被吞成
        总线名 'a'/'sum' —— 多比特设计的网数被大幅低估（adder4 13 网
        误并 4 网致 validate verilog 环失败）。
        """
        conns = []
        for i, part in enumerate(conn_str.split(',')):
            part = part.strip()
            # 命名连接 .port(signal) —— signal 可含位选（a[0]）
            port_match = re.match(r'\.\s*(\w+)\s*\(\s*([\w\[\].]+?)\s*\)',
                                  part)
            if port_match:
                conns.append((port_match.group(1), port_match.group(2)))
            else:
                # 位置连接：捕获 名字(可选[下标])，如 sum[0]、c1、a[0]
                wire = re.search(r'([a-zA-Z_]\w*(?:\s*\[\s*\d+\s*\])?)',
                                 part)
                if wire:
                    sig = wire.group(1).replace(' ', '')
                    conns.append((f'pin{i}', sig))
        return conns

    # ================================================================
    # 转换为EDF网表
    # ================================================================
    def to_edf_netlist(self, module: VerilogModule) -> Dict:
        """v3: 完整提取所有门级和模块级连接"""
        cells = {}
        nets = {}

        # 端口 → I/O单元
        for port in module.ports:
            ctype = {'input': 'INPUT', 'output': 'OUTPUT',
                    'inout': 'INOUT'}.get(port.direction, 'INPUT')
            cells[port.name] = {'type': ctype, 'size': (0.5, 0.5)}

        gate_type_map = {
            'and': 'AND2', 'or': 'OR2', 'xor': 'XOR2', 'xnor': 'XNOR2',
            'nand': 'NAND2', 'nor': 'NOR2', 'not': 'INV', 'buf': 'BUF',
            'dff': 'DFF_X1', 'sdf': 'SDFF_X1', 'latch': 'LAT_X1',
        }
        # M6.48 门级端口语义表（位置序 → 标准端口名）：
        # Verilog 门级惯例输出在前。DEF/LEF 消费者需语义 pin 名，
        # 原实现输出位置序 pin0/pin1…（OpenROAD 无法匹配 LEF PIN）。
        gate_pin_order = {
            'and': ['Y', 'A', 'B'], 'or': ['Y', 'A', 'B'],
            'xor': ['Y', 'A', 'B'], 'xnor': ['Y', 'A', 'B'],
            'nand': ['Y', 'A', 'B'], 'nor': ['Y', 'A', 'B'],
            'not': ['Y', 'A'], 'inv': ['Y', 'A'], 'buf': ['Y', 'A'],
            'dff': ['Q', 'CLK', 'D'], 'sdf': ['Q', 'CLK', 'D'],
            'latch': ['Q', 'EN', 'D'],
        }

        def add_connections(gate_list, prefix=''):
            for gate in gate_list:
                gtype_l = gate['type'].lower()
                cell_type = gate_type_map.get(
                    gtype_l,
                    gate['type'].upper() if any(c.isupper()
                                                for c in gate['type'][1:])
                    else 'CUSTOM')
                cell_name = prefix + gate['name']
                pins_order = gate_pin_order.get(gtype_l)
                cells[cell_name] = {'type': cell_type, 'size': (1.0, 0.5)}
                if pins_order:
                    cells[cell_name]['ports'] = list(pins_order)

                for idx, (pin_name, wire_name) in enumerate(
                        gate['connections']):
                    if not wire_name or not wire_name.strip():
                        continue
                    # 语义 pin 名：位置序 pin{i} → 端口序（如 Y/A/B）
                    if (pins_order and pin_name.startswith('pin')
                            and pin_name[3:].isdigit()):
                        i = int(pin_name[3:])
                        if i < len(pins_order):
                            pin_name = pins_order[i]
                    # 使用wire名称作为net名 (合并同一wire的所有连接)；
                    # 位选（a[0]/sum[1]）按独立电气网络展开，不吞并总线
                    net_name = f"n_{wire_name}"
                    if net_name not in nets:
                        nets[net_name] = {'ports': [], 'criticality': 0.5}
                    nets[net_name]['ports'].append((cell_name, pin_name))

                    # 连接到端口或已知cell（位选信号取总线前缀匹配端口）
                    bus = wire_name.split('[')[0].strip()
                    for port in module.ports:
                        if port.name == bus:
                            nets[net_name]['ports'].append((bus, wire_name))
                            if bus not in cells:
                                cells[bus] = {'type': 'OUTPUT' if port.direction == 'output' else 'INPUT', 'size': (0.5, 0.5)}
                            nets[net_name]['criticality'] = 0.9
                            break

        # 先处理门级实例
        add_connections(module.gate_instances)
        # 再处理模块实例
        add_connections(module.instances)

        return {'cells': cells, 'nets': nets}


def demo():
    """演示: 解析8位加法器"""
    source = """
module adder8(a, b, sum, cout);
  input [7:0] a;
  input [7:0] b;
  output [7:0] sum;
  output cout;
  wire [7:0] sum_w;
  wire [7:0] carry;

  // 半加器
  xor xor0(sum_w[0], a[0], b[0]);
  and and0(carry[0], a[0], b[0]);

  // 全加器链
  xor xor1(sum_w[1], a[1], b[1]);
  nand nand1(carry_w1, a[1], b[1]);
  xor xor1c(sum_w[1], sum_w[1], carry[0]);

  assign sum = sum_w;
  assign cout = carry[7];
endmodule
"""
    parser = VerilogParser()
    module = parser.parse(source)
    netlist = parser.to_edf_netlist(module)

    print(f"模块: {module.name}")
    print(f"端口: {[p.name for p in module.ports]}")
    print(f"门级: {[g['type'] for g in module.gate_instances]}")
    print(f"单元数: {len(netlist['cells'])}")
    print(f"连线数: {len(netlist['nets'])}")


if __name__ == "__main__":
    demo()
