"""Shortcut for the E03 development check, using only smoke seeds."""
import argparse
import json

from campaign_plan import counts, plan
from run_campaign import HERE, execute


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", required=True)
    parser.parse_args()
    config = json.loads((HERE / "configs/smoke_config.json").read_text(encoding="utf-8"))
    print("Smoke planned runs", counts(plan(config, "E03")))
    print("Saved", execute(config, family="E03"))
