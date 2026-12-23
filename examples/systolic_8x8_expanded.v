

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
    
                                    processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][0]),
                    .ifmap_in   (pe_ifmap_in[0][0]),
                    .ifmap_out  (pe_ifmap_out[0][0]),
                    .acc_in     (pe_acc[0][0]),
                    .acc_out    (pe_acc_out[0][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][0]),
                    .ifmap_in   (pe_ifmap_in[1][0]),
                    .ifmap_out  (pe_ifmap_out[1][0]),
                    .acc_in     (pe_acc[1][0]),
                    .acc_out    (pe_acc_out[1][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][0]),
                    .ifmap_in   (pe_ifmap_in[2][0]),
                    .ifmap_out  (pe_ifmap_out[2][0]),
                    .acc_in     (pe_acc[2][0]),
                    .acc_out    (pe_acc_out[2][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][0]),
                    .ifmap_in   (pe_ifmap_in[3][0]),
                    .ifmap_out  (pe_ifmap_out[3][0]),
                    .acc_in     (pe_acc[3][0]),
                    .acc_out    (pe_acc_out[3][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][0]),
                    .ifmap_in   (pe_ifmap_in[4][0]),
                    .ifmap_out  (pe_ifmap_out[4][0]),
                    .acc_in     (pe_acc[4][0]),
                    .acc_out    (pe_acc_out[4][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][0]),
                    .ifmap_in   (pe_ifmap_in[5][0]),
                    .ifmap_out  (pe_ifmap_out[5][0]),
                    .acc_in     (pe_acc[5][0]),
                    .acc_out    (pe_acc_out[5][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][0]),
                    .ifmap_in   (pe_ifmap_in[6][0]),
                    .ifmap_out  (pe_ifmap_out[6][0]),
                    .acc_in     (pe_acc[6][0]),
                    .acc_out    (pe_acc_out[6][0])
                );
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][0]),
                    .ifmap_in   (pe_ifmap_in[7][0]),
                    .ifmap_out  (pe_ifmap_out[7][0]),
                    .acc_in     (pe_acc[7][0]),
                    .acc_out    (pe_acc_out[7][0])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][1]),
                    .ifmap_in   (pe_ifmap_in[0][1]),
                    .ifmap_out  (pe_ifmap_out[0][1]),
                    .acc_in     (pe_acc[0][1]),
                    .acc_out    (pe_acc_out[0][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][1]),
                    .ifmap_in   (pe_ifmap_in[1][1]),
                    .ifmap_out  (pe_ifmap_out[1][1]),
                    .acc_in     (pe_acc[1][1]),
                    .acc_out    (pe_acc_out[1][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][1]),
                    .ifmap_in   (pe_ifmap_in[2][1]),
                    .ifmap_out  (pe_ifmap_out[2][1]),
                    .acc_in     (pe_acc[2][1]),
                    .acc_out    (pe_acc_out[2][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][1]),
                    .ifmap_in   (pe_ifmap_in[3][1]),
                    .ifmap_out  (pe_ifmap_out[3][1]),
                    .acc_in     (pe_acc[3][1]),
                    .acc_out    (pe_acc_out[3][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][1]),
                    .ifmap_in   (pe_ifmap_in[4][1]),
                    .ifmap_out  (pe_ifmap_out[4][1]),
                    .acc_in     (pe_acc[4][1]),
                    .acc_out    (pe_acc_out[4][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][1]),
                    .ifmap_in   (pe_ifmap_in[5][1]),
                    .ifmap_out  (pe_ifmap_out[5][1]),
                    .acc_in     (pe_acc[5][1]),
                    .acc_out    (pe_acc_out[5][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][1]),
                    .ifmap_in   (pe_ifmap_in[6][1]),
                    .ifmap_out  (pe_ifmap_out[6][1]),
                    .acc_in     (pe_acc[6][1]),
                    .acc_out    (pe_acc_out[6][1])
                );
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][1]),
                    .ifmap_in   (pe_ifmap_in[7][1]),
                    .ifmap_out  (pe_ifmap_out[7][1]),
                    .acc_in     (pe_acc[7][1]),
                    .acc_out    (pe_acc_out[7][1])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][2]),
                    .ifmap_in   (pe_ifmap_in[0][2]),
                    .ifmap_out  (pe_ifmap_out[0][2]),
                    .acc_in     (pe_acc[0][2]),
                    .acc_out    (pe_acc_out[0][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][2]),
                    .ifmap_in   (pe_ifmap_in[1][2]),
                    .ifmap_out  (pe_ifmap_out[1][2]),
                    .acc_in     (pe_acc[1][2]),
                    .acc_out    (pe_acc_out[1][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][2]),
                    .ifmap_in   (pe_ifmap_in[2][2]),
                    .ifmap_out  (pe_ifmap_out[2][2]),
                    .acc_in     (pe_acc[2][2]),
                    .acc_out    (pe_acc_out[2][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][2]),
                    .ifmap_in   (pe_ifmap_in[3][2]),
                    .ifmap_out  (pe_ifmap_out[3][2]),
                    .acc_in     (pe_acc[3][2]),
                    .acc_out    (pe_acc_out[3][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][2]),
                    .ifmap_in   (pe_ifmap_in[4][2]),
                    .ifmap_out  (pe_ifmap_out[4][2]),
                    .acc_in     (pe_acc[4][2]),
                    .acc_out    (pe_acc_out[4][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][2]),
                    .ifmap_in   (pe_ifmap_in[5][2]),
                    .ifmap_out  (pe_ifmap_out[5][2]),
                    .acc_in     (pe_acc[5][2]),
                    .acc_out    (pe_acc_out[5][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][2]),
                    .ifmap_in   (pe_ifmap_in[6][2]),
                    .ifmap_out  (pe_ifmap_out[6][2]),
                    .acc_in     (pe_acc[6][2]),
                    .acc_out    (pe_acc_out[6][2])
                );
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][2]),
                    .ifmap_in   (pe_ifmap_in[7][2]),
                    .ifmap_out  (pe_ifmap_out[7][2]),
                    .acc_in     (pe_acc[7][2]),
                    .acc_out    (pe_acc_out[7][2])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][3]),
                    .ifmap_in   (pe_ifmap_in[0][3]),
                    .ifmap_out  (pe_ifmap_out[0][3]),
                    .acc_in     (pe_acc[0][3]),
                    .acc_out    (pe_acc_out[0][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][3]),
                    .ifmap_in   (pe_ifmap_in[1][3]),
                    .ifmap_out  (pe_ifmap_out[1][3]),
                    .acc_in     (pe_acc[1][3]),
                    .acc_out    (pe_acc_out[1][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][3]),
                    .ifmap_in   (pe_ifmap_in[2][3]),
                    .ifmap_out  (pe_ifmap_out[2][3]),
                    .acc_in     (pe_acc[2][3]),
                    .acc_out    (pe_acc_out[2][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][3]),
                    .ifmap_in   (pe_ifmap_in[3][3]),
                    .ifmap_out  (pe_ifmap_out[3][3]),
                    .acc_in     (pe_acc[3][3]),
                    .acc_out    (pe_acc_out[3][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][3]),
                    .ifmap_in   (pe_ifmap_in[4][3]),
                    .ifmap_out  (pe_ifmap_out[4][3]),
                    .acc_in     (pe_acc[4][3]),
                    .acc_out    (pe_acc_out[4][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][3]),
                    .ifmap_in   (pe_ifmap_in[5][3]),
                    .ifmap_out  (pe_ifmap_out[5][3]),
                    .acc_in     (pe_acc[5][3]),
                    .acc_out    (pe_acc_out[5][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][3]),
                    .ifmap_in   (pe_ifmap_in[6][3]),
                    .ifmap_out  (pe_ifmap_out[6][3]),
                    .acc_in     (pe_acc[6][3]),
                    .acc_out    (pe_acc_out[6][3])
                );
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][3]),
                    .ifmap_in   (pe_ifmap_in[7][3]),
                    .ifmap_out  (pe_ifmap_out[7][3]),
                    .acc_in     (pe_acc[7][3]),
                    .acc_out    (pe_acc_out[7][3])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][4]),
                    .ifmap_in   (pe_ifmap_in[0][4]),
                    .ifmap_out  (pe_ifmap_out[0][4]),
                    .acc_in     (pe_acc[0][4]),
                    .acc_out    (pe_acc_out[0][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][4]),
                    .ifmap_in   (pe_ifmap_in[1][4]),
                    .ifmap_out  (pe_ifmap_out[1][4]),
                    .acc_in     (pe_acc[1][4]),
                    .acc_out    (pe_acc_out[1][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][4]),
                    .ifmap_in   (pe_ifmap_in[2][4]),
                    .ifmap_out  (pe_ifmap_out[2][4]),
                    .acc_in     (pe_acc[2][4]),
                    .acc_out    (pe_acc_out[2][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][4]),
                    .ifmap_in   (pe_ifmap_in[3][4]),
                    .ifmap_out  (pe_ifmap_out[3][4]),
                    .acc_in     (pe_acc[3][4]),
                    .acc_out    (pe_acc_out[3][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][4]),
                    .ifmap_in   (pe_ifmap_in[4][4]),
                    .ifmap_out  (pe_ifmap_out[4][4]),
                    .acc_in     (pe_acc[4][4]),
                    .acc_out    (pe_acc_out[4][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][4]),
                    .ifmap_in   (pe_ifmap_in[5][4]),
                    .ifmap_out  (pe_ifmap_out[5][4]),
                    .acc_in     (pe_acc[5][4]),
                    .acc_out    (pe_acc_out[5][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][4]),
                    .ifmap_in   (pe_ifmap_in[6][4]),
                    .ifmap_out  (pe_ifmap_out[6][4]),
                    .acc_in     (pe_acc[6][4]),
                    .acc_out    (pe_acc_out[6][4])
                );
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][4]),
                    .ifmap_in   (pe_ifmap_in[7][4]),
                    .ifmap_out  (pe_ifmap_out[7][4]),
                    .acc_in     (pe_acc[7][4]),
                    .acc_out    (pe_acc_out[7][4])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][5]),
                    .ifmap_in   (pe_ifmap_in[0][5]),
                    .ifmap_out  (pe_ifmap_out[0][5]),
                    .acc_in     (pe_acc[0][5]),
                    .acc_out    (pe_acc_out[0][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][5]),
                    .ifmap_in   (pe_ifmap_in[1][5]),
                    .ifmap_out  (pe_ifmap_out[1][5]),
                    .acc_in     (pe_acc[1][5]),
                    .acc_out    (pe_acc_out[1][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][5]),
                    .ifmap_in   (pe_ifmap_in[2][5]),
                    .ifmap_out  (pe_ifmap_out[2][5]),
                    .acc_in     (pe_acc[2][5]),
                    .acc_out    (pe_acc_out[2][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][5]),
                    .ifmap_in   (pe_ifmap_in[3][5]),
                    .ifmap_out  (pe_ifmap_out[3][5]),
                    .acc_in     (pe_acc[3][5]),
                    .acc_out    (pe_acc_out[3][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][5]),
                    .ifmap_in   (pe_ifmap_in[4][5]),
                    .ifmap_out  (pe_ifmap_out[4][5]),
                    .acc_in     (pe_acc[4][5]),
                    .acc_out    (pe_acc_out[4][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][5]),
                    .ifmap_in   (pe_ifmap_in[5][5]),
                    .ifmap_out  (pe_ifmap_out[5][5]),
                    .acc_in     (pe_acc[5][5]),
                    .acc_out    (pe_acc_out[5][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][5]),
                    .ifmap_in   (pe_ifmap_in[6][5]),
                    .ifmap_out  (pe_ifmap_out[6][5]),
                    .acc_in     (pe_acc[6][5]),
                    .acc_out    (pe_acc_out[6][5])
                );
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][5]),
                    .ifmap_in   (pe_ifmap_in[7][5]),
                    .ifmap_out  (pe_ifmap_out[7][5]),
                    .acc_in     (pe_acc[7][5]),
                    .acc_out    (pe_acc_out[7][5])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][6]),
                    .ifmap_in   (pe_ifmap_in[0][6]),
                    .ifmap_out  (pe_ifmap_out[0][6]),
                    .acc_in     (pe_acc[0][6]),
                    .acc_out    (pe_acc_out[0][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][6]),
                    .ifmap_in   (pe_ifmap_in[1][6]),
                    .ifmap_out  (pe_ifmap_out[1][6]),
                    .acc_in     (pe_acc[1][6]),
                    .acc_out    (pe_acc_out[1][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][6]),
                    .ifmap_in   (pe_ifmap_in[2][6]),
                    .ifmap_out  (pe_ifmap_out[2][6]),
                    .acc_in     (pe_acc[2][6]),
                    .acc_out    (pe_acc_out[2][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][6]),
                    .ifmap_in   (pe_ifmap_in[3][6]),
                    .ifmap_out  (pe_ifmap_out[3][6]),
                    .acc_in     (pe_acc[3][6]),
                    .acc_out    (pe_acc_out[3][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][6]),
                    .ifmap_in   (pe_ifmap_in[4][6]),
                    .ifmap_out  (pe_ifmap_out[4][6]),
                    .acc_in     (pe_acc[4][6]),
                    .acc_out    (pe_acc_out[4][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][6]),
                    .ifmap_in   (pe_ifmap_in[5][6]),
                    .ifmap_out  (pe_ifmap_out[5][6]),
                    .acc_in     (pe_acc[5][6]),
                    .acc_out    (pe_acc_out[5][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][6]),
                    .ifmap_in   (pe_ifmap_in[6][6]),
                    .ifmap_out  (pe_ifmap_out[6][6]),
                    .acc_in     (pe_acc[6][6]),
                    .acc_out    (pe_acc_out[6][6])
                );
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][6]),
                    .ifmap_in   (pe_ifmap_in[7][6]),
                    .ifmap_out  (pe_ifmap_out[7][6]),
                    .acc_in     (pe_acc[7][6]),
                    .acc_out    (pe_acc_out[7][6])
                );
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[0][7]),
                    .ifmap_in   (pe_ifmap_in[0][7]),
                    .ifmap_out  (pe_ifmap_out[0][7]),
                    .acc_in     (pe_acc[0][7]),
                    .acc_out    (pe_acc_out[0][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[1][7]),
                    .ifmap_in   (pe_ifmap_in[1][7]),
                    .ifmap_out  (pe_ifmap_out[1][7]),
                    .acc_in     (pe_acc[1][7]),
                    .acc_out    (pe_acc_out[1][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[2][7]),
                    .ifmap_in   (pe_ifmap_in[2][7]),
                    .ifmap_out  (pe_ifmap_out[2][7]),
                    .acc_in     (pe_acc[2][7]),
                    .acc_out    (pe_acc_out[2][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[3][7]),
                    .ifmap_in   (pe_ifmap_in[3][7]),
                    .ifmap_out  (pe_ifmap_out[3][7]),
                    .acc_in     (pe_acc[3][7]),
                    .acc_out    (pe_acc_out[3][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[4][7]),
                    .ifmap_in   (pe_ifmap_in[4][7]),
                    .ifmap_out  (pe_ifmap_out[4][7]),
                    .acc_in     (pe_acc[4][7]),
                    .acc_out    (pe_acc_out[4][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[5][7]),
                    .ifmap_in   (pe_ifmap_in[5][7]),
                    .ifmap_out  (pe_ifmap_out[5][7]),
                    .acc_in     (pe_acc[5][7]),
                    .acc_out    (pe_acc_out[5][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[6][7]),
                    .ifmap_in   (pe_ifmap_in[6][7]),
                    .ifmap_out  (pe_ifmap_out[6][7]),
                    .acc_in     (pe_acc[6][7]),
                    .acc_out    (pe_acc_out[6][7])
                );
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : pe_col
                processing_element #(.DATA_WIDTH(DATA_WIDTH)) pe_inst (
                    .clk        (clk),
                    .rst_n      (rst_n),
                    .weight_load(weight_load),
                    .weight_in  (pe_weight[7][7]),
                    .ifmap_in   (pe_ifmap_in[7][7]),
                    .ifmap_out  (pe_ifmap_out[7][7]),
                    .acc_in     (pe_acc[7][7]),
                    .acc_out    (pe_acc_out[7][7])
                );


    // 权重传播 (纵向)
    genvar wi;
    
                                    if (0 == 0) begin
                    assign pe_weight[0][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][0] = weight_data;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][0] = weight_data; else begin
                    assign pe_weight[wi][0] = pe_weight[wi-1][0];
                if (0 == 0) begin
                    assign pe_weight[0][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][1] = weight_data;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][1] = weight_data; else begin
                    assign pe_weight[wi][1] = pe_weight[wi-1][1];
                if (0 == 0) begin
                    assign pe_weight[0][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][2] = weight_data;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][2] = weight_data; else begin
                    assign pe_weight[wi][2] = pe_weight[wi-1][2];
                if (0 == 0) begin
                    assign pe_weight[0][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][3] = weight_data;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][3] = weight_data; else begin
                    assign pe_weight[wi][3] = pe_weight[wi-1][3];
                if (0 == 0) begin
                    assign pe_weight[0][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][4] = weight_data;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][4] = weight_data; else begin
                    assign pe_weight[wi][4] = pe_weight[wi-1][4];
                if (0 == 0) begin
                    assign pe_weight[0][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][5] = weight_data;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][5] = weight_data; else begin
                    assign pe_weight[wi][5] = pe_weight[wi-1][5];
                if (0 == 0) begin
                    assign pe_weight[0][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][6] = weight_data;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][6] = weight_data; else begin
                    assign pe_weight[wi][6] = pe_weight[wi-1][6];
                if (0 == 0) begin
                    assign pe_weight[0][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (1 == 0) begin
                    assign pe_weight[1][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (2 == 0) begin
                    assign pe_weight[2][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (3 == 0) begin
                    assign pe_weight[3][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (4 == 0) begin
                    assign pe_weight[4][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (5 == 0) begin
                    assign pe_weight[5][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (6 == 0) begin
                    assign pe_weight[6][7] = weight_data;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : weight_col
                if (7 == 0) begin
                    assign pe_weight[7][7] = weight_data; else begin
                    assign pe_weight[wi][7] = pe_weight[wi-1][7];
            end
        end


    // 数据流传播 (横向)
    genvar di;
    
                                    if (0 == 0) begin
                    assign pe_ifmap_in[0][0] = ifmap_data[0];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[1][0] = ifmap_data[1];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[2][0] = ifmap_data[2];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[3][0] = ifmap_data[3];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[4][0] = ifmap_data[4];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[5][0] = ifmap_data[5];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[6][0] = ifmap_data[6];
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : data_col
                if (0 == 0) begin
                    assign pe_ifmap_in[7][0] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][0] = pe_ifmap_out[di][0-1];
                if (1 == 0) begin
                    assign pe_ifmap_in[0][1] = ifmap_data[0];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[1][1] = ifmap_data[1];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[2][1] = ifmap_data[2];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[3][1] = ifmap_data[3];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[4][1] = ifmap_data[4];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[5][1] = ifmap_data[5];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[6][1] = ifmap_data[6];
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : data_col
                if (1 == 0) begin
                    assign pe_ifmap_in[7][1] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][1] = pe_ifmap_out[di][1-1];
                if (2 == 0) begin
                    assign pe_ifmap_in[0][2] = ifmap_data[0];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[1][2] = ifmap_data[1];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[2][2] = ifmap_data[2];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[3][2] = ifmap_data[3];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[4][2] = ifmap_data[4];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[5][2] = ifmap_data[5];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[6][2] = ifmap_data[6];
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : data_col
                if (2 == 0) begin
                    assign pe_ifmap_in[7][2] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][2] = pe_ifmap_out[di][2-1];
                if (3 == 0) begin
                    assign pe_ifmap_in[0][3] = ifmap_data[0];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[1][3] = ifmap_data[1];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[2][3] = ifmap_data[2];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[3][3] = ifmap_data[3];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[4][3] = ifmap_data[4];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[5][3] = ifmap_data[5];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[6][3] = ifmap_data[6];
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : data_col
                if (3 == 0) begin
                    assign pe_ifmap_in[7][3] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][3] = pe_ifmap_out[di][3-1];
                if (4 == 0) begin
                    assign pe_ifmap_in[0][4] = ifmap_data[0];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[1][4] = ifmap_data[1];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[2][4] = ifmap_data[2];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[3][4] = ifmap_data[3];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[4][4] = ifmap_data[4];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[5][4] = ifmap_data[5];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[6][4] = ifmap_data[6];
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : data_col
                if (4 == 0) begin
                    assign pe_ifmap_in[7][4] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][4] = pe_ifmap_out[di][4-1];
                if (5 == 0) begin
                    assign pe_ifmap_in[0][5] = ifmap_data[0];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[1][5] = ifmap_data[1];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[2][5] = ifmap_data[2];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[3][5] = ifmap_data[3];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[4][5] = ifmap_data[4];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[5][5] = ifmap_data[5];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[6][5] = ifmap_data[6];
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : data_col
                if (5 == 0) begin
                    assign pe_ifmap_in[7][5] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][5] = pe_ifmap_out[di][5-1];
                if (6 == 0) begin
                    assign pe_ifmap_in[0][6] = ifmap_data[0];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[1][6] = ifmap_data[1];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[2][6] = ifmap_data[2];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[3][6] = ifmap_data[3];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[4][6] = ifmap_data[4];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[5][6] = ifmap_data[5];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[6][6] = ifmap_data[6];
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : data_col
                if (6 == 0) begin
                    assign pe_ifmap_in[7][6] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][6] = pe_ifmap_out[di][6-1];
                if (7 == 0) begin
                    assign pe_ifmap_in[0][7] = ifmap_data[0];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[1][7] = ifmap_data[1];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[2][7] = ifmap_data[2];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[3][7] = ifmap_data[3];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[4][7] = ifmap_data[4];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[5][7] = ifmap_data[5];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[6][7] = ifmap_data[6];
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : data_col
                if (7 == 0) begin
                    assign pe_ifmap_in[7][7] = ifmap_data[7]; else begin
                    assign pe_ifmap_in[di][7] = pe_ifmap_out[di][7-1];
            end
        end


    // 累加链 (纵向)
    genvar ai;
    
                                    if (0 == 0) begin
                    assign pe_acc[0][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][0] = 0;
            for (0 = 0; 0 < 8; 0 = 0 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][0] = 0; else begin
                    assign pe_acc[ai][0] = pe_acc_out[ai-1][0];
                if (0 == 0) begin
                    assign pe_acc[0][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][1] = 0;
            for (1 = 0; 1 < 8; 1 = 1 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][1] = 0; else begin
                    assign pe_acc[ai][1] = pe_acc_out[ai-1][1];
                if (0 == 0) begin
                    assign pe_acc[0][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][2] = 0;
            for (2 = 0; 2 < 8; 2 = 2 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][2] = 0; else begin
                    assign pe_acc[ai][2] = pe_acc_out[ai-1][2];
                if (0 == 0) begin
                    assign pe_acc[0][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][3] = 0;
            for (3 = 0; 3 < 8; 3 = 3 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][3] = 0; else begin
                    assign pe_acc[ai][3] = pe_acc_out[ai-1][3];
                if (0 == 0) begin
                    assign pe_acc[0][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][4] = 0;
            for (4 = 0; 4 < 8; 4 = 4 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][4] = 0; else begin
                    assign pe_acc[ai][4] = pe_acc_out[ai-1][4];
                if (0 == 0) begin
                    assign pe_acc[0][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][5] = 0;
            for (5 = 0; 5 < 8; 5 = 5 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][5] = 0; else begin
                    assign pe_acc[ai][5] = pe_acc_out[ai-1][5];
                if (0 == 0) begin
                    assign pe_acc[0][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][6] = 0;
            for (6 = 0; 6 < 8; 6 = 6 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][6] = 0; else begin
                    assign pe_acc[ai][6] = pe_acc_out[ai-1][6];
                if (0 == 0) begin
                    assign pe_acc[0][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (1 == 0) begin
                    assign pe_acc[1][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (2 == 0) begin
                    assign pe_acc[2][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (3 == 0) begin
                    assign pe_acc[3][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (4 == 0) begin
                    assign pe_acc[4][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (5 == 0) begin
                    assign pe_acc[5][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (6 == 0) begin
                    assign pe_acc[6][7] = 0;
            for (7 = 0; 7 < 8; 7 = 7 + 1) begin : acc_col
                if (7 == 0) begin
                    assign pe_acc[7][7] = 0; else begin
                    assign pe_acc[ai][7] = pe_acc_out[ai-1][7];
                if (ai == 8-1) begin
                    assign ofmap_data[aj] = pe_acc_out[ai][aj];
                end
            end
        end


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

