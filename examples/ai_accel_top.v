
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
