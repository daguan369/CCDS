
// EDF-AI 存内计算宏 (IMC Macro) — 8x8
// 基于全息对偶 S⊗O = j·I

module imc_macro_8x8 #(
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

    // 8x8 SRAM + Compute
    reg [DATA_WIDTH-1:0] memory [7:0][7:0];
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
