# LinePulse

**Find which packaging-line receiver tick ran late, what elapsed while it was stalled, and when it recovered.**

LinePulse is a small C timing collector with a reproducible two-run comparison. It makes a single controlled receiver stall visible instead of leaving the operator with a generic “events missing” log. It does not connect to a PLC, access any customer system, or claim physical timing performance.

## Status and evidence

- **Linux host proof:** strict C11 build, real wall-time monotonic captures, paired CSV, and an offline graph. They are stamped `host-posix` / **not QNX evidence**. No fabricated sample recordings are needed.
- **Native QNX 8.0 proof:** built with SDP 8.0 (`qcc -Vgcc_ntox86_64`) and executed in a QEMU x86_64 guest. The collector used the QNX `SIGEV_PULSE` → `MsgReceivePulse` path. The baseline had no threshold breaches; the controlled stall yielded one observation 97.48 ms late and four skipped schedule positions.
- See [native CSV captures and report](evidence/qnx/README.md). These measurements are from a VM, not production hardware.

## Try now on a POSIX host

You need a C11 compiler, make, and Python 3.10+ (standard library only).

```sh
make test
make demo-host
```

Open `build/host-evidence/report.html` in a browser. The folder also has the baseline and injected-stall source CSV. The comparison requires matching source tags, periods, thresholds, and sample counts. It rejects malformed rows and misnumbered schedule positions.

## Build on QNX 8.0 and capture native evidence

1. Use the [official QNX Everywhere getting-started instructions](https://qnx.software/en/developers/get-started/getting-started-guide) to sign in with **your** myQNX account, obtain the applicable free license, and install QNX Software Development Platform 8.0 and the Quick Start Target Image for QEMU. Bring up the image according to the README shipped with that release. Do not commit the SDK, license, or guest image to your repo.
2. On the Linux build host, source the installed SDP environment script (typically `~/qnx800/qnxsdp-env.sh`). Verify the compiler and run:

   ```sh
   qcc -V
   make qnx
   ```

   Default target is QNX x86_64 via `qcc -Vgcc_ntox86_64`. Use `make qnx QNX_VARIANT=gcc_ntoaarch64le` **after** a clean build if you intentionally selected an arm64 guest; the binary must match the guest. Use the image's documented method to transfer `build/linepulse-qnx` to the guest, such as its configured SCP endpoint. No fixed guest credentials or ports are assumed.
3. Inside the QNX guest, confirm `uname -a`. Run both captures with identical arguments:

   ```sh
   chmod +x ./linepulse-qnx
   ./linepulse-qnx --help
   ./linepulse-qnx --run baseline --period-ms 20 --samples 90 --threshold-ms 8 > baseline.csv
   ./linepulse-qnx --run stall --period-ms 20 --samples 90 --threshold-ms 8 --stall-ms 115 > stall.csv
   head -n 2 baseline.csv
   ```

   The source field and help must say `qnx-pulse`. A run exits nonzero on timing/API error; do not use a partial capture. Copy both CSVs back to the host (no user data), then use:

   ```sh
   python3 tools/compare.py baseline.csv stall.csv --out report.html
   ```

4. Native acceptance: show QNX boot/version and target/toolchain; record both native CLI runs; confirm the injected row goes over threshold and reports skipped slots; confirm the following normal rows recover, or accurately report if they don't. Show a baseline and stall repeat using the same guest. Preserve raw traces, the build command and the standalone report next to any public demo video. Guest variability is expected; do not guarantee a numerical value or use these results as hardware benchmarking.

## What is measured

The collector uses a one-shot absolute monotonic schedule: on QNX it arms the native timer, then receives its pulse from an IPC channel. On the stall run a bounded sleep deliberately delays this receiver once after arming, not the actual clock. Sampling captures actual time immediately after wake, preallocates rows, and writes CSV only after the timing loop. All timestamps are relative to start. Lateness is observed minus scheduled time; a positive late value above the configured threshold flags the row. If further nominal deadlines elapsed without an observation, they are recorded separately as skipped positions, not OS message drops. The sequence advances directly to the next unobserved future slot. Comparison reports P95, maximum, over-threshold observations, skipped slots and recovery from the injected deadline. The CSV is timing telemetry, not a measurement of industrial safety, PLC scheduling, or simulator performance.

[QNX 8.0 timer API](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) · [QNX pulse receive API](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html)

## License

[MIT](LICENSE) covers this repository's original project code and documentation. QNX SDP and its runtime are not distributed here and remain under their own terms.
