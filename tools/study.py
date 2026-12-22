"""Portable study entry point. Use the project root as the working directory."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if Path.cwd() != ROOT:
    raise SystemExit("Run from the project root.")
sys.path.insert(0, str(ROOT))
os.environ["MPLBACKEND"] = "Agg"
from research_data import read_json, require, save_json, sha

BASE = Path("results/corrected")
REFERENCE = Path("results/corrected/phase5_20261221_225353_457")


def utc():
    return datetime.now(timezone.utc).isoformat()


def environment(folder):
    paths = [*Path(".").glob("*.py"), *Path("tests").glob("*.py"),
             *Path("configs").glob("*.json"), Path("tools/study.py"),
             Path("requirements.txt"), folder/"protocol.md"]
    packages = [s.split("==")[0] for s in Path("requirements.txt").read_text().splitlines()
                if "==" in s and not s.startswith("#")]
    save_json(folder/"environment.json", dict(frozen=utc(), python=sys.version,
              platform=platform.platform(), processor=platform.processor(),
              versions={name:version(name) for name in packages},
              sha256={p.as_posix():sha(p) for p in paths}))


def run(folder, *args):
    """Execute with the current interpreter. Keep wall times and relative commands."""
    command = list(map(str,args))
    before = time.perf_counter()
    print("python", *command, flush=True)
    proc = subprocess.run([sys.executable, "-B", *command], env=dict(os.environ, MPLBACKEND="Agg"))
    with (folder/"commands.txt").open("a",encoding="utf-8") as f:
        print(utc(), f"{time.perf_counter()-before:.3f}s", "exit", proc.returncode,
              "python", *command, file=f)
    proc.check_returncode()


def generate(folder,kind,*,choices=None,family=None):
    from run_campaign import execute
    config = read_json(Path("configs")/(kind+"_config.json"))
    before = time.perf_counter()
    path = execute(config, family=family, secondary=choices, execute_formal=True).relative_to(ROOT)
    with (folder/"commands.txt").open("a",encoding="utf-8") as f:
        print(utc(),f"{time.perf_counter()-before:.3f}s","run_campaign.execute",
              kind, family, choices, path.as_posix(), file=f)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["saved","representative","fresh"])
    parser.add_argument("--replay",action="store_true",help="Replay all saved algorithmic observations")
    args = parser.parse_args()
    if args.replay and args.mode!="saved":
        parser.error("--replay applies to saved only. Fresh always includes verification.")
    index = read_json(REFERENCE/"statistics/index.json")
    inputs = {name:BASE/index[name] for name in ("tuning","primary","secondary")}
    dest = BASE/(args.mode+"_"+uuid4().hex)
    dest.mkdir()
    print("New study",dest,flush=True)
    shutil.copyfile(REFERENCE/"protocol.md",dest/"protocol.md")
    environment(dest)
    manifest = dict(mode=args.mode, started=utc(), environment_sha256=sha(dest/"environment.json"),
                    replay=args.replay or args.mode=="fresh")
    save_json(dest/"start.json",manifest)
    if args.mode=="representative":
        path = generate(dest,"evaluation",family="E09")
        actual = read_json(path/"manifest.json")["completed"]["E09"]
        reference = read_json(inputs["primary"]/"manifest.json")["completed"]["E09"]
        require(actual==reference,"E09 algorithm digest/count mismatch")
        inputs = {"representative":path}
        print("E09 matched",actual)
    else:
        if args.mode=="fresh":
            inputs["tuning"] = generate(dest,"tuning")
            run(dest,"select_parameters.py",inputs["tuning"],dest/"selection")
            selection = dest/"selection/selected.json"
            locked = sha(selection)
            require(locked == read_json(dest/"selection/freeze.json")["selected_sha256"],"Freeze")
            # Campaign names store timestamps at whole-second resolution.
            time.sleep(1.1)
            inputs["primary"] = generate(dest,"evaluation")
            require(sha(selection)==locked,"Selection changed")
            inputs["secondary"] = generate(dest,"evaluation",choices=read_json(selection))
            study = dest
        else:
            study = REFERENCE
            shutil.copytree(REFERENCE/"selection",dest/"selection")
            # Preserve the original dated freeze when rebuilding from saved runs.
            require(sha(dest/"selection/selected.json")==read_json(REFERENCE/"selection/freeze.json")
                    ["selected_sha256"],"Invalid selection")
        paths = [study,inputs["tuning"],inputs["primary"],inputs["secondary"]]
        if manifest["replay"]:
            run(dest,"verify_campaign.py",*paths,dest/"verification.json")
        run(dest,"analyze_campaign.py",*paths,dest/"statistics")
        run(dest,"plot_campaign.py",dest/"statistics",inputs["primary"],dest/"figures")
        run(dest,"check_statistics.py",dest, *paths[1:],dest/"checks.json")
        run(dest,"summarize_study.py",dest,dest/"analysis.md")
        # The frozen summary template uses this local link for its interpretation.
        with (dest/"Phase5_completion.md").open("x",encoding="utf-8") as f:
            f.write("# Reading this run\n\n[Results guide](../../../docs/RESULTS_GUIDE.md)\n\n"
                    "See analysis.md for this run's actual tables. The guide describes the reference study.\n")
        if args.mode=="saved":
            files = [f for sub in ("statistics","figures") for f in (REFERENCE/sub).rglob("*")
                     if f.is_file()]
            changed = [f.relative_to(REFERENCE).as_posix() for f in files
                       if sha(f)!=sha(dest/f.relative_to(REFERENCE))]
            manifest["byte_differences"] = changed
            require(not any(f.endswith(".csv") for f in changed),"CSV mismatch")
            print("Saved output files compared",len(files),"byte differences",changed)
    manifest.update(finished=utc(),campaigns={k:dict(path=p.as_posix(),sha256=sha(p/"manifest.json"))
                                             for k,p in inputs.items()},
                    outputs={p.relative_to(dest).as_posix():sha(p)
                             for p in sorted(dest.rglob("*")) if p.is_file()})
    save_json(dest/"run.json",manifest)
    print("Verified study",dest)


if __name__=="__main__":
    main()
