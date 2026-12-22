"""Create a compact, regenerable reading guide to the unrounded formal CSVs."""
from argparse import ArgumentParser
from pathlib import Path
from research_data import records, read_json, require, sha


def display(value):
    try:
        return f"{float(value):.3f}".rstrip("0").rstrip(".")
    except ValueError:
        return value


def render(study,output):
    folder = study/"statistics"
    for name,digest in read_json(folder/"index.json")["files"].items():
        require(sha(folder/name)==digest,"Changed CSV")
    lines = ["# EE-353 experimental results","",
             "Read alongside [the interpretation](Phase5_completion.md) and [the protocol](protocol.md).",
             "Figures show means unless labeled otherwise. Tables here round to three decimals.",
             "Each condition has ten traffic runs per method. The E08 across rows each use three graph means.",
             "D is estimated delay in ms. C and O are percentages of link-steps above 80% and 100% utilization.",
             "X sums offered load over capacity in Mbps across links, averaged over time.",
             "Moves and both return counts are totals per 100-step run. Decision cost excludes initialization.",
             "See [sample distributions](statistics/summary.csv) and [paired differences](statistics/paired.csv) for unrounded values.",
             "A zero timing offset means the first eligible window succeeded. NA means no observation.",""]

    def section(title,rows,columns):
        lines.extend(["## "+title,""," | ".join(columns), " | ".join(["---"]*len(columns))])
        for row in rows:
            lines.append(" | ".join(display(row[k]) for k in columns.values()))
        lines.append("")

    def get(family):
        return list(records(folder/(family+".csv")))

    common = dict(Method="method",D="mean_delay_ms",C="congested_link_time_pct",
                  O="overloaded_link_time_pct",X="mean_excess_load_mbps",Moves="total_route_changes")
    cost = dict(Init_ms="initial_routing_ms",Decision_ms="decision_time_ms")
    scores = list(records(study/"selection/candidate_scores.csv"))
    section("T01 · Five lowest scores per method",[r for r in scores if int(r["position"])<=5],
            dict(Method="method",Rank="position",Alpha="alpha",Margin="h",J="mean_J"))
    lines.extend(["[All 50 candidates](selection/candidate_scores.csv) · [Frozen parameters](selection/selected.json)",""])
    for family,title in [("E01","Steady"),("E02","Noisy"),("E03","Ablation")]:
        section(family+" · "+title,get(family),dict(Load="scale",Noise="noise",**common,
                Immediate="total_route_reversals",Distinct="total_distinct_route_reversals"))
    focus = [r for r in get("paired") if r["family"] in ("E02","E03","E02T") and
             r["scale"]=="2.0" and r["noise"]=="0.3" and r["metric"]=="mean_delay_ms" and
             (r["family"]!="E03" or {r["comparison"],r["baseline"]}-{"A","B","C1","C2"})]
    section("Delay difference in ms at 2× and 30% noise · positive favors the second method",
            focus,dict(Source="family",First="baseline",Second="comparison",Difference="mean",
                       SD="sd",Lower95="lower95",Upper95="upper95",Percent="relative_pct"))
    for family,label in [("E04","Alpha"),("E05","Margin"),("E06","Interval")]:
        section(family+" · "+label+" at 2× and 30% noise",get(family),{label:"setting",**common,**cost})
    section("E07 · Delay phases and mean of surge congestion peaks (%)",get("E07"),
            dict(Surge="surge",Method="method",Before="pre_delay_ms",During="delay_during_hotspot_ms",
                 After="post_delay_ms",Peak="surge_peak_congestion_pct",During_C="during_congested_link_time_pct",
                 During_O="during_overloaded_link_time_pct",During_X="during_mean_excess_mbps"))
    section("E07 · Success out of ten and conditional mean steps",get("E07"),
            dict(Surge="surge",Method="method",Reactions="reaction_steps_success",Reaction="reaction_steps",
                 Targets="target_steps_success",Target="target_steps",Recoveries="recovery_steps_success",
                 Recovery="recovery_steps"))
    section("E08 · Individual graphs followed by size summaries",get("E08"),
            dict(Graph="topology",Seed="topology_seed",Offered_Mbps="mean_total_offered_mbps",**common,**cost))
    section("E09 · Shared bridge",get("E09"),common)
    section("E02 secondary · T suffix denotes tuning selection",get("E02T"),
            dict(Load="scale",Noise="noise",**common))
    with output.open("x",encoding="utf-8") as dest:
        dest.write("\n".join(lines))
    print("Wrote",output)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("study",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    render(args.study,args.output)
