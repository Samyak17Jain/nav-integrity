// Platform-neutral Week 4 v0 conceptual RTL core.
// Hardware reports stream-health faults; software owns response policy.

module timestamp_health_monitor #(
    parameter integer IMU_GAP_US  = 8000,
    parameter integer GNSS_GAP_US = 64000,
    parameter integer GNSS_STALE_US = 96000
) (
    input  logic        clk,
    input  logic        reset,

    input  logic        imu_valid,
    input  logic [63:0] imu_timestamp_us,

    input  logic        gnss_valid,
    input  logic [63:0] gnss_timestamp_us,

    input  logic [63:0] now_us,

    output logic        imu_gap,
    output logic        gnss_gap,
    output logic        gnss_stale,
    output logic        duplicate,
    output logic        out_of_order
);

    logic imu_seen, gnss_seen;
    logic [63:0] prev_imu, prev_gnss;

    always_ff @(posedge clk) begin
        if (reset) begin
            imu_seen      <= 1'b0;
            gnss_seen     <= 1'b0;
            imu_gap       <= 1'b0;
            gnss_gap      <= 1'b0;
            gnss_stale    <= 1'b0;
            duplicate     <= 1'b0;
            out_of_order  <= 1'b0;
            prev_imu      <= '0;
            prev_gnss     <= '0;
        end else begin
            imu_gap      <= 1'b0;
            gnss_gap     <= 1'b0;
            duplicate    <= 1'b0;
            out_of_order <= 1'b0;

            if (imu_valid) begin
                if (imu_seen) begin
                    if (imu_timestamp_us == prev_imu)
                        duplicate <= 1'b1;
                    else if (imu_timestamp_us < prev_imu)
                        out_of_order <= 1'b1;
                    else if ((imu_timestamp_us - prev_imu) > IMU_GAP_US)
                        imu_gap <= 1'b1;
                end
                prev_imu <= imu_timestamp_us;
                imu_seen <= 1'b1;
            end

            if (gnss_valid) begin
                if (gnss_seen) begin
                    if (gnss_timestamp_us == prev_gnss)
                        duplicate <= 1'b1;
                    else if (gnss_timestamp_us < prev_gnss)
                        out_of_order <= 1'b1;
                    else if ((gnss_timestamp_us - prev_gnss) > GNSS_GAP_US)
                        gnss_gap <= 1'b1;
                end
                prev_gnss <= gnss_timestamp_us;
                gnss_seen <= 1'b1;
            end

            if (gnss_seen &&
                ((now_us - prev_gnss) > GNSS_STALE_US))
                gnss_stale <= 1'b1;
            else
                gnss_stale <= 1'b0;
        end
    end
endmodule

// Integration note (Person D, 2026-08-26): received from Person H as part
// of the Week4 completion bundle. No testbench, no simulation run, and no
// pass/fail evidence accompany this module in this repository - see
// rtl/verification_checklist.md, which lists required cases but is a
// checklist, not executable verification. Several of this project's own
// prior docs (docs/hardware_decisions_h_week4.md, D's recommended
// response to item 1) held that RTL shouldn't start until the pre-RTL
// gaps closed: a second independently-validated real log, the golden-
// model code actually pushed, and timestamp_sample field placement
// confirmed. As of this commit none of those three is confirmed closed
// (see docs/week4_report_H.md's caveat and this bundle's own
// docs/hardware_decision_signoff.md, whose sign-off fields are blank) -
// flagging that this arrived ahead of the sequence the team had agreed
// to, not blocking it from being recorded in the repo.
//
// Scope call (2026-08-26): a real testbench for this module is explicit
// future scope, not required for v0. Not being chased further this sprint.
