# Native QNX timing evidence

- OS: QNX 8.0.0 (x86_64), booted in a QEMU software-emulated guest.
- Build: QNX Software Development Platform 8.0, `qcc -Vgcc_ntox86_64`, C11.
- Capture: 90 samples per run, 20 ms nominal period, 8 ms alert threshold.
- `baseline.csv` and `stall.csv` are separate captures from the guest.
  The source field is `qnx-pulse` in every observation.
- The baseline recorded 0 observations above threshold and 0 elapsed positions.
  The controlled receiver stall recorded 1 observation above threshold
  (97.483458 ms late) and 4 elapsed nominal positions at slot 31.
- `report.html` is generated directly from those CSV files. Open it locally
  or regenerate it with `python3 tools/compare.py evidence/qnx/baseline.csv evidence/qnx/stall.csv --out report.html`.

Skipped positions are nominal schedule points, not OS message drops. This is
a controlled virtual-machine run, not physical hardware performance evidence.
The proprietary SDK, guest image, compiled QNX binary, and license are not
included. See the root README for the build and independent reproduction steps.
