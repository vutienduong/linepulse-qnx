"""Render a standalone report from two comparable LinePulse CSV recordings."""
import argparse
import csv
from html import escape
from math import ceil
from pathlib import Path

FIELDS = ("source", "run", "sequence", "target_ns", "actual_ns", "lateness_ns",
          "period_ns", "threshold_ns", "over_threshold", "skipped_after", "injected_stall")


def load(path, expected_run):
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"{path}: unexpected CSV columns")
        rows = []
        for line in reader:
            if len(rows) >= 100000:
                raise ValueError("more than 100,000 rows")
            if None in line or line["source"] not in ("qnx-pulse", "host-posix") or line["run"] != expected_run:
                raise ValueError(f"{path}: unexpected source or run")
            row = dict(line)
            for field in FIELDS[2:]:
                row[field] = int(line[field])
            period, threshold = row["period_ns"], row["threshold_ns"]
            late = row["actual_ns"] - row["target_ns"]
            expected_seq = 1 if not rows else rows[-1]["sequence"] + 1 + rows[-1]["skipped_after"]
            if not (
                period > 0 and threshold > 0
                and row["sequence"] == expected_seq
                and row["target_ns"] == expected_seq * period
                and row["actual_ns"] >= 0
                and row["lateness_ns"] == late
                and row["over_threshold"] == (late > threshold)
                and row["skipped_after"] == max(0, late) // period
                and row["injected_stall"] in (0, 1)
                and (not rows or (
                    row["source"] == rows[0]["source"]
                    and period == rows[0]["period_ns"]
                    and threshold == rows[0]["threshold_ns"]
                    and row["actual_ns"] >= rows[-1]["actual_ns"]
                ))
            ):
                raise ValueError(f"{path}: inconsistent row {len(rows) + 1}")
            rows.append(row)
    if len(rows) < 6:
        raise ValueError(f"{path}: fewer than six observations")
    injected = [i for i, row in enumerate(rows) if row["injected_stall"]]
    if injected != ([len(rows) // 3] if expected_run == "stall" else []):
        raise ValueError(f"{path}: unexpected injection markers")
    return rows


def metrics(rows):
    late = sorted(r["lateness_ns"] for r in rows)
    stall = next((r for r in rows if r["injected_stall"]), None)
    recovery = None
    if stall:
        recovery = next((r["actual_ns"] - stall["target_ns"] for r in rows
                         if r["sequence"] > stall["sequence"] and not r["over_threshold"]), None)
    return (late[ceil(len(late)*.95)-1], late[-1], sum(r["over_threshold"] for r in rows),
            sum(r["skipped_after"] for r in rows), recovery)


def render(base, stalled):
    keys = ("source", "period_ns", "threshold_ns")
    if len(base) != len(stalled) or any(base[0][k] != stalled[0][k] for k in keys):
        raise ValueError("recordings must have equal source, sample count, period and threshold")
    source = base[0]["source"]
    capture = ("Linux/POSIX host fallback • not QNX evidence" if source == "host-posix"
               else "QNX pulse mode • CSV timing is not a hardware certification")
    threshold = base[0]["threshold_ns"]
    allrows = base + stalled
    ymin = min(0, min(r["lateness_ns"] for r in allrows))
    ymax = max(max(r["lateness_ns"] for r in allrows), threshold) * 1.12
    xmax = max(r["target_ns"] for r in allrows)
    x = lambda v: 56 + v / xmax * 804
    y = lambda v: 234 - (v-ymin)/(ymax-ymin)*194
    ms = lambda value: f"{value/1e6:,.2f} ms"
    def series(rows, color):
        segments, segment = [], []
        for row in rows:
            px, py = x(row["target_ns"]), y(row["lateness_ns"])
            segment.append((px, py))
            if row["skipped_after"]:
                segments.append(segment)
                segment = []
        if segment:
            segments.append(segment)
        output = []
        for segment in segments:
            if len(segment) == 1:
                px, py = segment[0]
                output.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2" fill="{color}"/>')
            else:
                coords = " ".join(f"{px:.2f},{py:.2f}" for px, py in segment)
                output.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"/>')
        return "".join(output)
    def tablerow(name, rows):
        p95, max_v, bad, skipped, rec = metrics(rows)
        recovery = ms(rec) if rec is not None else ("Not observed" if name == "Stall" else "—")
        return (f"<tr><th>{name}</th><td>{ms(p95)}</td><td>{ms(max_v)}</td>"
                f"<td>{bad}</td><td>{skipped}</td><td>{recovery}</td></tr>")
    injected = next(row for row in stalled if row["injected_stall"])
    missed = max(injected["skipped_after"], 0)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LinePulse — receiver timing comparison</title>
<style>
body{{margin:0;background:#07111d;color:#ebf2f9;font:15px system-ui,sans-serif}}
main{{max-width:1000px;margin:auto;padding:2.8rem 1rem}}h1{{font-size:3.5rem;margin:.18em 0}}
.eyebrow{{text-transform:uppercase;letter-spacing:.15em;color:#73d7d6}}.badge{{display:inline-block;background:#193248;padding:.5rem .7rem;border-radius:.5rem}}
section{{background:#101f31;border:1px solid #284159;border-radius:1rem;margin:1rem 0;padding:1rem}}
svg{{width:100%;height:auto}}table{{border-collapse:collapse;width:100%;min-width:560px}}td,th{{text-align:left;padding:.65rem;border-bottom:1px solid #284159}}.scroll{{overflow:auto}}
.a{{color:#73d7d6}}.b{{color:#ffb46c}}p{{line-height:1.5}} small{{color:#c4d1dd}}
</style><main><div class="eyebrow">Line diagnostics | controlled receiver fault</div><h1>LinePulse</h1>
<p class="badge">{escape(capture)}</p>
<p>{len(base)} observed intervals per run. Period {ms(base[0]["period_ns"])}. Alert threshold {ms(threshold)}.</p>
<section><h2>Where the receiver fell behind</h2>
<p><strong class="a">Baseline</strong> · <strong class="b">Injected stall</strong> · dotted threshold</p>
<svg viewBox="0 0 900 273" role="img" aria-labelledby="plot">
<title id="plot">Overlay of late arrival by scheduled time. Orange marks the injected receiver stall.</title>
<path d="M56 32V234H860" fill="none" stroke="#7291a8"/>
<line x1="56" y1="{y(threshold):.2f}" x2="860" y2="{y(threshold):.2f}" stroke="#d4e1eb" stroke-dasharray="5 5"/>
{series(base, "#73d7d6")}
{series(stalled, "#ffb46c")}
<circle cx="{x(injected["target_ns"]):.2f}" cy="{y(injected["lateness_ns"]):.2f}" r="5" fill="#ffc28b"/>
<text x="57" y="23" fill="#d4e1eb" font-size="11">Lateness (ms) • top {ms(ymax)}</text>
<text x="58" y="253" fill="#d4e1eb" font-size="11">Scheduled time from start → {ms(xmax)}</text>
</svg>
<p>Injected at scheduled slot {injected["sequence"]}. Receiver observed it {ms(injected["lateness_ns"])} late;
{missed} additional nominal slot(s) elapsed before the next timer was armed.</p>
</section><section class="scroll"><h2>Compare the runs</h2><table><thead><tr><th>Run</th><th>P95 late</th>
<th>Max late</th><th>Over threshold</th><th>Skipped slots</th><th>Recovery from stall deadline</th></tr></thead>
<tbody>{tablerow("Baseline",base)}{tablerow("Stall",stalled)}</tbody></table>
<p><small>Recovery is the first subsequent sample at or below threshold, measured from the scheduled deadline of the injected sample.
Skipped slots are elapsed calendar positions on the monotonic schedule, not dropped OS messages.
The stall is injected in the receiver; this is a timing diagnostic, not a benchmark or a certification.</small></p>
</section></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("stall")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        html = render(load(args.baseline, "baseline"), load(args.stall, "stall"))
        Path(args.out).write_text(html, encoding="utf-8")
    except (OSError, ValueError, TypeError) as err:
        parser.exit(2, f"LinePulse: {err}\n")


if __name__ == "__main__":
    main()
