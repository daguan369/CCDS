
// EDF-AI 脉动阵列加速器 — 8x8 Systolic Array
// 基于EDF全息对偶: S⊗O = j·I
// 存储和计算统一为存在度场的两个投影

module systolic_array_8x8 #(
    parameter DATA_WIDTH = 8
)(
    input  wire                     clk,
    input  wire                     rst_n,
    // 权重加载
    input  wire                     weight_load,
    input  wire [DATA_WIDTH-1:0]    weight_data,
    // 输入特征
    input  wire                     ifmap_valid,
    input  wire [DATA_WIDTH-1:0]    ifmap_data [7:0],
    // 输出
    output wire                     ofmap_valid,
    output wire [DATA_WIDTH*2-1:0]  ofmap_data [7:0],
    // 控制
    output wire                     busy
);

    // 处理单元 (PE) 阵列
    wire [DATA_WIDTH-1:0]  pe_weight  [7:0][7:0];
    wire [DATA_WIDTH-1:0]  pe_ifmap_in  [7:0][7:0];
    wire [DATA_WIDTH-1:0]  pe_ifmap_out [7:0][7:0];
    wire [DATA_WIDTH*2-1:0] pe_acc     [7:0][7:0];
    wire [DATA_WIDTH*2-1:0] pe_acc_out [7:0][7:0];

    genvar i, j;
    generate
        for (i = 0; i < 8; i = i + 1) begin : pe_row
            for (j = 0; j < 8; j = j + 1) begin : pe_col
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
        for (wi = 0; wi < 8; wi = wi + 1) begin : weight_prop
            for (wj = 0; wj < 8; wj = wj + 1) begin : weight_col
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
        for (di = 0; di < 8; di = di + 1) begin : data_prop
            for (dj = 0; dj < 8; dj = dj + 1) begin : data_col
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
        for (ai = 0; ai < 8; ai = ai + 1) begin : acc_prop
            for (aj = 0; aj < 8; aj = aj + 1) begin : acc_col
                if (ai == 0) begin
                    assign pe_acc[ai][aj] = 0;
                end else begin
                    assign pe_acc[ai][aj] = pe_acc_out[ai-1][aj];
                end
                if (ai == 8-1) begin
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
    assign ofmap_valid = cycle_cnt >= 8;
    assign busy = ifmap_valid && cycle_cnt < 16;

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
