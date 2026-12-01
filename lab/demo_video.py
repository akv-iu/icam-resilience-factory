"""Make a 90-second captioned walkthrough from matching saved real runs (requires FFmpeg)."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from lab.evidence import write_json
from lab.runs import ROOT, RunStore


def slides(baseline, faulty):
    if baseline["mode"] != "baseline" or baseline["gate"] != "READY" or faulty["mode"] != "D01" or faulty["gate"] != "BLOCKED":
        raise ValueError("Video requires a READY baseline and a BLOCKED D01 real run")
    if any(baseline[key] != faulty[key] for key in ("source_digest", "policy_digest", "suite")):
        raise ValueError("Runs must use identical source, policy and suite")
    if not baseline["cleanup_verified"] or not faulty["cleanup_verified"]:
        raise ValueError("Both runs require verified cleanup")

    def observed(run):
        case = next(c for c in run["tests"] if "test_t08_revocation_during_outage_denies_old_admin_token" in c["nodeid"])
        return next(s["actual"] for s in case["steps"] if s["action"].startswith("Reconnect, reconcile"))

    good, bad = observed(baseline), observed(faulty)
    if good["status"] != 403 or bad["status"] != 200 or not good["token_unexpired"] or not bad["token_unexpired"]:
        raise ValueError("Saved T08 evidence does not demonstrate the required defect")
    count = baseline["expected_count"]
    return [
        ("Identity access under disruption", [
            "Recorded evidence walkthrough - 90 seconds",
            "Generated from saved real release-v1 runs.",
            "Two Keycloaks, a controlled network proxy, and a protected API.",
            f"Source fingerprint: {baseline['source_digest'][:20]}",
            "These are measured results from an independent synthetic local lab.",
        ]),
        ("Baseline / READY", [
            f"{baseline['counts']['passed']} of {count} required checks passed.",
            f"Failures: {baseline['counts']['failed']}   Errors: {baseline['counts']['error']}   Skips: {baseline['counts']['skipped']}",
            f"Measured execution: {baseline['elapsed_seconds']:.2f} seconds.",
            "Proxy and synthetic account cleanup were verified.",
            f"Run: {baseline['id']}",
        ]),
        ("The policy being tested", [
            "Ordinary access: successful sync less than 120 seconds ago.",
            "Admin access: healthy sync confirmed less than 2 seconds ago.",
            "Reconnection: identity changes must converge within 15 seconds.",
            "Token lifetime and identity freshness are checked independently.",
            "These are explicit lab thresholds, not industry-wide standards.",
        ]),
        ("Baseline / revocation enforced", [
            "T08 cuts the enterprise sync link, then revokes Bob's admin role.",
            "After reconnection, the same old token requests admin access.",
            f"Actual HTTP status: {good['status']}   Expected: 403",
            f"Measured recovery: {good['recovery_seconds']:.3f} seconds.",
            f"Denial reason: {good['body']['error']}; the old token was unexpired.",
        ]),
        ("D01 / BLOCKED", [
            "The faulty reference deliberately ignores role removal during sync.",
            "The identical T08 assertion detects the retained privilege.",
            f"Actual HTTP status: {bad['status']}   Expected: 403",
            f"{faulty['counts']['passed']} passed / {faulty['counts']['failed']} failed / {faulty['counts']['error']} errors.",
            "The failed assertion blocks this build. Cleanup was verified.",
        ]),
        ("Reproduce and inspect the evidence", [
            "python -m lab.runs --mode baseline",
            "python -m lab.runs --mode D01",
            "Open /console for recorded runs, phase evidence and JSON downloads.",
            "This gate covers the fixed release-v1 contract.",
            "Revision ordering, D02 and production compliance remain outside scope.",
        ]),
    ]


def render(baseline, faulty):
    content = slides(baseline, faulty)
    directory = ROOT / "artifacts" / "demo"
    directory.mkdir(parents=True, exist_ok=True)
    font = Path("C:/Windows/Fonts/segoeui.ttf") if Path("C:/Windows/Fonts/segoeui.ttf").exists() else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    shutil.copyfile(font, directory / "font.ttf")
    filters = ["drawbox=x=0:y=0:w=iw:h=12:color=0x77a4ff:t=fill",
               "drawbox=x=52:y=195:w=1176:h=410:color=0x192a44:t=fill"]
    srt = []
    for index, (title, lines) in enumerate(content):
        start, end = index * 15, (index + 1) * 15
        (directory / f"title-{index}.txt").write_text(title, encoding="utf-8")
        enable = f"gte(t,{start})*lt(t,{end})"
        filters.append(f"drawtext=fontfile=font.ttf:textfile=title-{index}.txt:expansion=none:fontsize=44:fontcolor=0xf2f6ff:x=80:y=104:enable='{enable}'")
        # Explicit baselines avoid platform font metrics changing multiline spacing.
        for line_index, line in enumerate(lines):
            name = f"body-{index}-{line_index}.txt"
            (directory / name).write_text(line, encoding="utf-8")
            filters.append(f"drawtext=fontfile=font.ttf:textfile={name}:expansion=none:fontsize=27:fontcolor=0xd8e4f7:x=80:y={228 + line_index * 65}:enable='{enable}'")
        def stamp(seconds):
            return f"00:{seconds // 60:02}:{seconds % 60:02},000"
        srt.append(f"{index + 1}\n{stamp(start)} --> {stamp(end)}\n{title}\n" + "\n".join(lines))
    (directory / "label.txt").write_text("ICAM RESILIENCE FACTORY / RECORDED REAL EVIDENCE", encoding="utf-8")
    (directory / "footer.txt").write_text("Captioned evidence walkthrough / generated from actual saved runs / no narration", encoding="utf-8")
    filters += ["drawtext=fontfile=font.ttf:textfile=label.txt:expansion=none:fontsize=20:fontcolor=0x94b6fb:x=80:y=48",
                "drawtext=fontfile=font.ttf:textfile=footer.txt:expansion=none:fontsize=19:fontcolor=0xb0c0d9:x=80:y=655"]
    (directory / "captions.srt").write_text("\n\n".join(srt) + "\n", encoding="utf-8")
    output = directory / "milestone-4.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x101a2c:s=1280x720:r=24:d=90", "-vf", ",".join(filters), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)],
                   cwd=directory, check=True, timeout=120)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height", "-of", "json", str(output)],
                           capture_output=True, text=True, timeout=10, check=True)
    metadata = json.loads(probe.stdout)
    if abs(float(metadata["format"]["duration"]) - 90) > 0.1 or metadata["streams"][0] != {"width": 1280, "height": 720}:
        raise RuntimeError("Video duration or dimensions failed verification")
    write_json(directory / "demo.json", {"baseline": baseline["id"], "D01": faulty["id"],
               "source_digest": baseline["source_digest"], "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "video_sha256": hashlib.sha256(output.read_bytes()).hexdigest(), **metadata})
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", help="saved READY baseline run ID")
    parser.add_argument("faulty", help="saved BLOCKED D01 run ID")
    args = parser.parse_args()
    store = RunStore()
    print(render(store.get(args.baseline), store.get(args.faulty)))
