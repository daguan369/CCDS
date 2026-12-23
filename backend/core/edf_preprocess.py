"""
CCDS Verilog预处理器 — 展开generate块 (简化版)
"""
import os
import re, os


def expand_verilog(source: str) -> str:
    """两遍扫描: generate块 → 裸for循环"""
    source = _scan(source, r'generate\s*\n(.*?)\n\s*endgenerate')
    source = _scan(source, r'.*')  # match whole file for bare for loops
    return source


def _scan(source: str, pattern: str) -> str:
    """扫描并展开匹配区域中的for循环"""
    for m in list(re.finditer(pattern, source, re.DOTALL))[::-1]:
        body = m.group(1) if m.lastindex else m.group(0)
        expanded = _expand_once(body)
        if expanded != body:
            source = source[:m.start()] + '\n' + expanded + '\n' + source[m.end():]
    return source


def _expand_once(text: str) -> str:
    """展开一层for循环，产生唯一实例名"""
    for fm in list(re.finditer(
            r'for\s*\(\s*(\w+)\s*=\s*(\d+)\s*;\s*'
            r'\1\s*<\s*(\d+)\s*;\s*'
            r'\1\s*=\s*\1\s*\+\s*(\d+)\s*\)\s*'
            r'begin\s*:\s*(\w+)\s*\n(.*?)\n\s*end\b',
            text, re.DOTALL))[::-1]:
        v, s, e, st, label, inner = (fm.group(1), int(fm.group(2)), int(fm.group(3)),
                               int(fm.group(4)), fm.group(5), fm.group(6))
        parts = []
        for idx in range(s, e, st):
            code = re.sub(rf'\b{v}\b', str(idx), inner)
            code = re.sub(rf'\[{v}\+(\d+)\]', lambda m: f'[{idx+int(m.group(1))}]', code)
            code = re.sub(rf'\[{v}\-(\d+)\]', lambda m: f'[{idx-int(m.group(1))}]', code)
            # 唯一实例名: 将模块实例化名称添加索引后缀
            # module_name inst_name (...) → module_name inst_name_{idx} (...)
            code = re.sub(
                r'(\w+)\s+(?:#\s*\([^)]*\)\s*)?(\w+)\s*(\()',
                lambda m, i=idx: f'{m.group(1)} {m.group(2)}_{i} {m.group(3)}',
                code)
            parts.append(code)
        text = text[:fm.start()] + '\n'.join(parts) + text[fm.end():]
    return text


def expand_file(input_path: str, output_path: str = None) -> str:
    with open(input_path, 'r') as f:
        src = f.read()
    expanded = expand_verilog(src)
    if output_path is None:
        base, ext = os.path.splitext(input_path)
        output_path = f"{base}_expanded{ext}"
    with open(output_path, 'w') as f:
        f.write(expanded)
    return output_path


if __name__ == "__main__":
    inp = os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'examples', 'systolic_8x8.v')
    out = expand_file(inp)
    with open(out) as f:
        lines = f.readlines()
    inst_count = sum(1 for l in lines if 'pe_inst' in l)
    print(f"{len(lines)}行, {inst_count} PE实例, 输出: {out}")
