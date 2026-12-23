"""
CCDS EDF-AI 存算一体加速器架构生成器

生成8x8脉动阵列 + 存内计算宏的完整Verilog RTL。
基于EDF全息对偶 S⊗O = j·I — 存储和计算统一为存在度场的两个投影。
"""
import os


def generate_systolic_array_verilog(rows: int = 8, cols: int = 8,
                                    data_width: int = 8) -> str:
    """生成脉动阵列的Verilog RTL"""
    verilog = f"""
// EDF-AI 脉动阵列加速器 — {rows}x{cols} Systolic Array
// 基于EDF全息对偶: S⊗O = j·I
// 存储和计算统一为存在度场的两个投影

module systolic_array_{rows}x{cols} #(
    parameter DATA_WIDTH = {data_width}
)(
    input  wire                     clk,
    input  wire                     rst_n,
    // 权重加载
    input  wire                     weight_load,
    input  wire [DATA_WIDTH-1:0]    weight_data,
    // 输入特征
    input  wire                     ifmap_valid,
    input  wire [DATA_WIDTH-1:0]    ifmap_data [{cols-1}:0],
    // 输出
    output wire                     ofmap_valid,
    output wire [DATA_WIDTH*2-1:0]  ofmap_data [{cols-1}:0],
    // 控制
    output wire                     busy
);

    // 处理单元 (PE) 阵列
    wire [DATA_WIDTH-1:0]  pe_weight  [{rows-1}:0][{cols-1}:0];
    wire [DATA_WIDTH-1:0]  pe_ifmap_in  [{rows-1}:0][{cols-1}:0];
    wire [DATA_WIDTH-1:0]  pe_ifmap_out [{rows-1}:0][{cols-1}:0];
    wire [DATA_WIDTH*2-1:0] pe_acc     [{rows-1}:0][{cols-1}:0];
    wire [DATA_WIDTH*2-1:0] pe_acc_out [{rows-1}:0][{cols-1}:0];

    genvar i, j;
    generate
        for (i = 0; i < {rows}; i = i + 1) begin : pe_row
            for (j = 0; j < {cols}; j = j + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[i][j]),
                    .ifmap_in   (pe_ifmap_in[i][j]),
                    .ifmap_out  (pe_ifmap_out[i][j]),
                    .acc_in     (pe_acc[i][j]),
                    .acc_out    (pe_acc_out[i][j])
                );
            end
        end
    endgenerate

    // 权重传播 (纵向)
    genvar wi;
    generate
        for (wi = 0; wi < {rows}; wi = wi + 1) begin : weight_prop
            for (wj = 0; wj < {cols}; wj = wj + 1) begin : weight_col
                if (wi == 0) begin
                    assign pe_weight[wi][wj] = weight_data;
                end else begin
                    assign pe_weight[wi][wj] = pe_weight[wi-1][wj];
                end
            end
        end
    endgenerate

    // 数据流传播 (横向)
    genvar di;
    generate
        for (di = 0; di < {rows}; di = di + 1) begin : data_prop
            for (dj = 0; dj < {cols}; dj = dj + 1) begin : data_col
                if (dj == 0) begin
                    assign pe_ifmap_in[di][dj] = ifmap_data[di];
                end else begin
                    assign pe_ifmap_in[di][dj] = pe_ifmap_out[di][dj-1];
                end
            end
        end
    endgenerate

    // 累加链 (纵向)
    genvar ai;
    generate
        for (ai = 0; ai < {rows}; ai = ai + 1) begin : acc_prop
            for (aj = 0; aj < {cols}; aj = aj + 1) begin : acc_col
                if (ai == 0) begin
                    assign pe_acc[ai][aj] = 0;
                end else begin
                    assign pe_acc[ai][aj] = pe_acc_out[ai-1][aj];
                end
                if (ai == {rows}-1) begin
                    assign ofmap_data[aj] = pe_acc_out[ai][aj];
                end
            end
        end
    endgenerate

    // 控制信号 (简化)
    reg [3:0] cycle_cnt;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) cycle_cnt <= 0;
        else if (ifmap_valid) cycle_cnt <= cycle_cnt + 1;
    end
    assign ofmap_valid = cycle_cnt >= {rows};
    assign busy = ifmap_valid && cycle_cnt < {rows + cols};

endmodule


// 处理单元 PE: W*A + ACC
module processing_element #(
    parameter DATA_WIDTH = 8
)(
    input  wire                     clk,
    input  wire                     rst_n,
    input  wire                     weight_load,
    input  wire [DATA_WIDTH-1:0]    weight_in,
    input  wire [DATA_WIDTH-1:0]    ifmap_in,
    output wire [DATA_WIDTH-1:0]    ifmap_out,
    input  wire [DATA_WIDTH*2-1:0]  acc_in,
    output reg  [DATA_WIDTH*2-1:0]  acc_out
);

    reg [DATA_WIDTH-1:0] weight_reg;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            weight_reg <= 0;
            acc_out <= 0;
        end else begin
            if (weight_load) weight_reg <= weight_in;
            acc_out <= acc_in + (weight_reg * ifmap_in);
        end
    end

    assign ifmap_out = ifmap_in;

endmodule
"""
    return verilog


def generate_imc_macro_verilog(size: int = 8) -> str:
    """生成存内计算宏的Verilog RTL"""
    return f"""
// EDF-AI 存内计算宏 (IMC Macro) — {size}x{size}
// 基于全息对偶 S⊗O = j·I

module imc_macro_{size}x{size} #(
    parameter DATA_WIDTH = 8
)(
    input  wire                     clk,
    input  wire                     rst_n,
    input  wire                     compute_en,
    input  wire [3:0]               row_addr,
    input  wire [3:0]               col_addr,
    input  wire [DATA_WIDTH-1:0]    write_data,
    input  wire                     write_en,
    output wire [DATA_WIDTH*2-1:0]  read_result
);

    // {size}x{size} SRAM + Compute
    reg [DATA_WIDTH-1:0] memory [{size-1}:0][{size-1}:0];
    reg [DATA_WIDTH*2-1:0] accumulator;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            accumulator <= 0;
        end else begin
            if (write_en)
                memory[row_addr][col_addr] <= write_data;
            if (compute_en)
                accumulator <= accumulator +
                    memory[row_addr][col_addr] *
                    memory[col_addr][row_addr];
        end
    end

    assign read_result = accumulator;

endmodule
"""


def generate_top_verilog() -> str:
    """生成顶层AI加速器"""
    return """
// EDF-AI 存算一体加速器 — 顶层
// 8x8脉动阵列 + IMC宏 + AXI4接口

module edf_ai_accelerator_top (
    input  wire         clk,
    input  wire         rst_n,
    // AXI4-Lite 配置接口
    input  wire [31:0]  s_axi_awaddr,
    input  wire         s_axi_awvalid,
    output wire         s_axi_awready,
    input  wire [31:0]  s_axi_wdata,
    input  wire         s_axi_wvalid,
    output wire         s_axi_wready,
    output wire [31:0]  s_axi_rdata,
    output wire         s_axi_rvalid,
    input  wire         s_axi_rready,
    // 中断
    output wire         irq_done
);

    // 配置寄存器
    reg [31:0] cfg_ctrl;
    reg [31:0] cfg_status;
    reg [31:0] cfg_result [7:0];

    wire busy;
    wire [15:0] ofmap_data [7:0];

    // 8x8 脉动阵列
    systolic_array_8x8 #(.DATA_WIDTH(8)) sa_inst (
        .clk         (clk),
        .rst_n       (rst_n),
        .weight_load (cfg_ctrl[0]),
        .weight_data (cfg_ctrl[15:8]),
        .ifmap_valid (cfg_ctrl[1]),
        .ifmap_data  ({cfg_ctrl[15:8], cfg_ctrl[15:8], cfg_ctrl[15:8], cfg_ctrl[15:8],
                       cfg_ctrl[15:8], cfg_ctrl[15:8], cfg_ctrl[15:8], cfg_ctrl[15:8]}),
        .ofmap_data  (ofmap_data),
        .ofmap_valid (cfg_status[0]),
        .busy        (busy)
    );

    // 状态更新
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            cfg_ctrl <= 0;
            cfg_status <= 0;
        end else begin
            if (s_axi_awvalid && s_axi_wvalid) begin
                cfg_ctrl <= s_axi_wdata;
            end
            cfg_status[0] <= !busy && cfg_ctrl[1];
            cfg_status[1] <= busy;
        end
    end

    assign s_axi_awready = 1'b1;
    assign s_axi_wready = 1'b1;
    assign s_axi_rdata = cfg_status;
    assign s_axi_rvalid = 1'b1;
    assign irq_done = cfg_status[0];

endmodule
"""


def demo():
    """生成AI加速器的完整Verilog"""
    out_dir = os.path.join(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'examples')
    os.makedirs(out_dir, exist_ok=True)

    print("=" * 60)
    print("  EDF-AI 存算一体加速器 — RTL生成")
    print("=" * 60)

    # 生成所有文件
    files = {
        "ai_accel_top.v": generate_top_verilog(),
        "systolic_8x8.v": generate_systolic_array_verilog(8, 8),
        "imc_macro_8x8.v": generate_imc_macro_verilog(8),
    }

    total_lines = 0
    for fname, content in files.items():
        path = os.path.join(out_dir, fname)
        with open(path, 'w') as f:
            f.write(content)
        lines = content.count('\n')
        total_lines += lines
        print(f"  {fname}: {lines}行")

    print(f"  总计: {total_lines}行 Verilog RTL")
    print(f"  输出目录: {out_dir}")
    print(f"  可输入CCDS进行全流程设计")

    return out_dir


if __name__ == "__main__":
    demo()
