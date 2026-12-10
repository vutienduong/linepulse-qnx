# Evidence from the Linux host fallback

These two captures came from the compiled collector using the POSIX monotonic clock, with 90 observed samples per run, a 20 ms nominal period and an 8 ms alert threshold. The stall case deliberately delayed one receiver once (115 ms). Neither capture used QNX or QEMU.

- Baseline: 0 observations above threshold, 0 elapsed unobserved slots, 0.20 ms maximum lateness.
- Injected receiver stall: 1 observation above threshold, 4 elapsed unobserved slots, 95.20 ms maximum lateness; first recovered observation 100.09 ms after the injected scheduled deadline.
- Open `report.html` to inspect the graph and table. Both CSVs are verbatim runtime output and can be passed to `tools/compare.py`.

Results vary with load. These are demonstration measurements, not benchmarks or hardware claims.

Screenshot: [linepulse-host.png](linepulse-host.png), captured from the generated HTML in Chromium.
