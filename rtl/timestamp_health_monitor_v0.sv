// Week 4 v0 conceptual RTL implementation.
// Scope: timestamp + stream health only.
// Physical bus/register packing is intentionally outside this module.

module timestamp_health_monitor_v0 #(
    parameter int TS_W = 64,
    parameter int COUNT_W = 32
) (
    input  logic                 clk,
    input  logic                 reset,
    input  logic                 enable,
    input  logic                 clear_faults,

    input  logic                 imu_valid,
    input  logic [TS_W-1:0]      imu_timestamp_us,

    input  logic                 gnss_valid,
    input  logic [TS_W-1:0]      gnss_timestamp_us,

    input  logic [TS_W-1:0]      now_timestamp_us,
    input  logic [TS_W-1:0]      imu_gap_limit_us,
    input  logic [TS_W-1:0]      gnss_gap_limit_us,
    input  logic [TS_W-1:0]      gnss_stale_limit_us,

    output logic                 imu_gap,
    output logic                 gnss_gap,
    output logic                 gnss_stale,
    output logic                 duplicate,
    output logic                 out_of_order,

    output logic [COUNT_W-1:0]   imu_gap_count,
    output logic [COUNT_W-1:0]   gnss_gap_count,
    output logic [COUNT_W-1:0]   gnss_stale_count,
    output logic [COUNT_W-1:0]   duplicate_count,
    output logic [COUNT_W-1:0]   out_of_order_count,

    output logic [TS_W-1:0]      last_imu_timestamp_us,
    output logic [TS_W-1:0]      last_gnss_timestamp_us,

    // 0=INIT, 1=NOMINAL, 2=DEGRADED, 3=FAULT
    output logic [1:0]           integrity_state
);

    logic imu_initialized, gnss_initialized;
    logic fault_latched;

    function automatic [COUNT_W-1:0] sat_inc(
        input [COUNT_W-1:0] value
    );
        if (&value)
            sat_inc = value;
        else
            sat_inc = value + 1'b1;
    endfunction

    always_ff @(posedge clk) begin
        if (reset) begin
            imu_gap              <= 1'b0;
            gnss_gap             <= 1'b0;
            gnss_stale           <= 1'b0;
            duplicate            <= 1'b0;
            out_of_order         <= 1'b0;
            imu_gap_count        <= '0;
            gnss_gap_count       <= '0;
            gnss_stale_count     <= '0;
            duplicate_count      <= '0;
            out_of_order_count   <= '0;
            last_imu_timestamp_us <= '0;
            last_gnss_timestamp_us <= '0;
            imu_initialized      <= 1'b0;
            gnss_initialized     <= 1'b0;
            fault_latched        <= 1'b0;
            integrity_state      <= 2'd0;
        end else if (enable) begin
            // Event flags are pulses except GNSS stale, which is level-like.
            imu_gap      <= 1'b0;
            gnss_gap     <= 1'b0;
            duplicate    <= 1'b0;
            out_of_order <= 1'b0;

            if (clear_faults) begin
                fault_latched <= 1'b0;
            end

            if (imu_valid) begin
                if (!imu_initialized) begin
                    imu_initialized       <= 1'b1;
                    last_imu_timestamp_us <= imu_timestamp_us;
                end else if (imu_timestamp_us < last_imu_timestamp_us) begin
                    out_of_order       <= 1'b1;
                    out_of_order_count <= sat_inc(out_of_order_count);
                    fault_latched      <= 1'b1;
                end else if (imu_timestamp_us == last_imu_timestamp_us) begin
                    duplicate      <= 1'b1;
                    duplicate_count <= sat_inc(duplicate_count);
                end else begin
                    if ((imu_timestamp_us - last_imu_timestamp_us) > imu_gap_limit_us) begin
                        imu_gap       <= 1'b1;
                        imu_gap_count <= sat_inc(imu_gap_count);
                    end
                    last_imu_timestamp_us <= imu_timestamp_us;
                end
            end

            if (gnss_valid) begin
                if (!gnss_initialized) begin
                    gnss_initialized       <= 1'b1;
                    last_gnss_timestamp_us <= gnss_timestamp_us;
                end else if (gnss_timestamp_us < last_gnss_timestamp_us) begin
                    out_of_order       <= 1'b1;
                    out_of_order_count <= sat_inc(out_of_order_count);
                    fault_latched      <= 1'b1;
                end else if (gnss_timestamp_us == last_gnss_timestamp_us) begin
                    duplicate       <= 1'b1;
                    duplicate_count <= sat_inc(duplicate_count);
                end else begin
                    if ((gnss_timestamp_us - last_gnss_timestamp_us) > gnss_gap_limit_us) begin
                        gnss_gap       <= 1'b1;
                        gnss_gap_count <= sat_inc(gnss_gap_count);
                    end
                    last_gnss_timestamp_us <= gnss_timestamp_us;
                end
            end

            if (gnss_initialized &&
                (now_timestamp_us - last_gnss_timestamp_us) > gnss_stale_limit_us) begin
                if (!gnss_stale)
                    gnss_stale_count <= sat_inc(gnss_stale_count);
                gnss_stale <= 1'b1;
            end else begin
                gnss_stale <= 1'b0;
            end

            if (fault_latched || out_of_order)
                integrity_state <= 2'd3;
            else if (imu_gap || gnss_gap || gnss_stale || duplicate)
                integrity_state <= 2'd2;
            else if (imu_initialized && gnss_initialized)
                integrity_state <= 2'd1;
            else
                integrity_state <= 2'd0;
        end
    end
endmodule
