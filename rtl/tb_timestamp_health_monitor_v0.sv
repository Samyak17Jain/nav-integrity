`timescale 1us/1ns

module tb_timestamp_health_monitor_v0;
    logic clk = 0;
    always #1 clk = ~clk;

    logic reset, enable, clear_faults;
    logic imu_valid, gnss_valid;
    logic [63:0] imu_timestamp_us, gnss_timestamp_us, now_timestamp_us;
    logic [63:0] imu_gap_limit_us, gnss_gap_limit_us, gnss_stale_limit_us;

    logic imu_gap, gnss_gap, gnss_stale, duplicate, out_of_order;
    logic [31:0] imu_gap_count, gnss_gap_count, gnss_stale_count;
    logic [31:0] duplicate_count, out_of_order_count;
    logic [63:0] last_imu_timestamp_us, last_gnss_timestamp_us;
    logic [1:0] integrity_state;

    timestamp_health_monitor_v0 dut (.*);

    task automatic tick;
        begin
            @(posedge clk);
            #0.1;
        end
    endtask

    initial begin
        enable = 1;
        clear_faults = 0;
        imu_valid = 0;
        gnss_valid = 0;
        imu_timestamp_us = 0;
        gnss_timestamp_us = 0;
        now_timestamp_us = 0;
        imu_gap_limit_us = 8000;
        gnss_gap_limit_us = 64000;
        gnss_stale_limit_us = 96000;

        reset = 1;
        tick();
        reset = 0;

        // First samples initialize both streams.
        imu_valid = 1; imu_timestamp_us = 1000000;
        gnss_valid = 1; gnss_timestamp_us = 1000000;
        tick();
        imu_valid = 0; gnss_valid = 0;

        if (integrity_state !== 2'd1) $fatal("FAIL: expected NOMINAL after initialization");

        // IMU gap: 12 ms > 8 ms.
        imu_valid = 1; imu_timestamp_us = 1012000;
        tick();
        imu_valid = 0;
        if (!imu_gap) $fatal("FAIL: IMU gap not detected");
        if (imu_gap_count !== 1) $fatal("FAIL: IMU gap counter");

        // Duplicate timestamp.
        imu_valid = 1; imu_timestamp_us = 1012000;
        tick();
        imu_valid = 0;
        if (!duplicate) $fatal("FAIL: duplicate not detected");
        if (duplicate_count !== 1) $fatal("FAIL: duplicate counter");

        // Out of order -> FAULT.
        imu_valid = 1; imu_timestamp_us = 1005000;
        tick();
        imu_valid = 0;
        if (!out_of_order) $fatal("FAIL: out-of-order not detected");
        if (integrity_state !== 2'd3) $fatal("FAIL: expected FAULT");

        // Reset clears state/counters.
        reset = 1;
        tick();
        reset = 0;
        if (integrity_state !== 2'd0) $fatal("FAIL: reset did not return to INIT");
        if (imu_gap_count !== 0 || duplicate_count !== 0 || out_of_order_count !== 0)
            $fatal("FAIL: counters not cleared");

        // Reinitialize and test GNSS stale.
        imu_valid = 1; imu_timestamp_us = 2000000;
        gnss_valid = 1; gnss_timestamp_us = 2000000;
        tick();
        imu_valid = 0; gnss_valid = 0;

        now_timestamp_us = 2097000; // 97 ms after GNSS
        tick();
        if (!gnss_stale) $fatal("FAIL: GNSS stale not detected");
        if (gnss_stale_count !== 1) $fatal("FAIL: GNSS stale counter");

        $display("PASS: timestamp_health_monitor_v0 testbench");
        $finish;
    end
endmodule

// Integration note (Person D, 2026-08-26): received from Person H, along
// with rtl/timestamp_health_monitor_v0.sv, as a real testbench - a
// genuine improvement over the prior bundle's testbench-less RTL. No HDL
// simulator (verilator/iverilog) is installed in this environment, so
// this has not actually been run - checked, neither is on PATH, and
// per docs/rtl_verification.md's own honesty note, no pass is claimed
// without simulator output.
//
// Manually traced instead (standard SystemVerilog non-blocking-assignment
// semantics, not simulation) and found what looks like a real one-cycle
// lag bug in timestamp_health_monitor_v0.sv's integrity_state logic:
// within a single always_ff block, every read of a sibling signal
// (imu_initialized, gnss_initialized, imu_gap, gnss_gap, duplicate,
// out_of_order, fault_latched) in the integrity_state computation sees
// that signal's value from BEFORE this clock edge, not the value just
// computed earlier in the same block this cycle - non-blocking reads
// don't see this cycle's own non-blocking writes. Tracing this
// testbench's own first check (line ~49, integrity_state !== NOMINAL
// immediately after the initialization tick) through that semantics:
// imu_initialized/gnss_initialized are still 0 (pre-edge) when
// integrity_state is computed that same cycle, so integrity_state would
// resolve to INIT (0), not NOMINAL (1) - the testbench's own first
// assertion looks like it would fail. The out-of-order/FAULT check
// (line ~70) traces the same way: it would read the previous cycle's
// stale `duplicate` flag and land on DEGRADED, not FAULT.
//
// Not independently confirmed by actual simulation - please run this
// with verilator or iverilog on a machine that has one before trusting
// either the RTL or this note over the other.
