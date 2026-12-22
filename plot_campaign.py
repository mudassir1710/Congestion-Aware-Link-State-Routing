"""Render formal study charts with CSV references for every measured artist coordinate."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from research_data import campaign, read_json, records, require, save_json, sha, table

MAIN = ["A","B","C1","C2"]
ALL = ["A","B","E","H","C1","S","P","W","C2"]
INK = "#172f49"
COLORS = dict(zip(ALL+["C1T","C2T"],["#485268","#ce5419","#b18620","#cc748d",
              "#275eb5","#80549f","#a54267","#63952e","#008473","#87a8e8","#54b9a2"]))
MARK = dict(zip(COLORS,"os^dv><PXhD"))
D,C,O,X,R,V,F,T = ("mean_delay_ms","congested_link_time_pct","overloaded_link_time_pct",
                    "mean_excess_load_mbps","total_route_changes","total_distinct_route_reversals",
                    "changes_per_flow_step","decision_time_ms")
LABEL = {D:"Estimated delay (ms)",C:"Congested link-time (%)",O:"Overloaded link-time (%)",
         X:"Excess offered load (Mbps)",R:"Applied changes / run",V:"Distinct returns / run",
         F:"Changes / flow / step",T:"Decision time (ms / run)",
         "avg_delay_ms":"Estimated delay (ms)","congested_links_pct":"Congested links (%)",
         "recovery_steps_success":"Recovered runs (of 10)","recovery_steps":"Steps to recovery",
         "surge_peak_congestion_pct":"Peak congested links (%)"}
NAMES = {"A":"A   Static","B":"B   Naive","C1":"C1","C2":"C2","C1T":"C1 tuned","C2T":"C2 tuned"}
SCALES = [.5,1,1.5,2,2.5,3]
SURGES = ["random","localized"]
PRIMARY = "2× load   /   30% noise   /   ten paired traffic seeds"
plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
    "axes.edgecolor":"#a4b1c1","axes.titleweight":"bold","axes.titlepad":10,
    "axes.labelcolor":INK,"text.color":INK,"xtick.color":INK,"ytick.color":INK,
    "axes.axisbelow":True,"grid.color":"#dce4ed","pdf.fonttype":42,"font.family":"DejaVu Sans"})


def load_data(folder,primary):
    index = read_json(folder/"index.json")
    require(index["primary"]==primary.name,"Wrong input")
    campaign(primary,"evaluation","primary")
    data = {}
    selection = folder.parent/"selection"
    scores = selection/"candidate_scores.csv"
    require(sha(scores)==read_json(selection/"freeze.json")["scores_sha256"], "Tuning scores changed")
    data["scores"] = [dict(r,source="selection/candidate_scores.csv",line=i)
                      for i,r in enumerate(records(scores),2)]
    for file,digest in index["files"].items():
        require(sha(folder/file)==digest, "Statistics changed "+file)
        data[Path(file).stem] = [dict(r,source=file,line=i)
                                 for i,r in enumerate(records(folder/file),2)]
    return data


class Charts:
    def __init__(self,folder,primary,output,preview):
        self.data = load_data(folder,primary)
        self.primary = primary
        self.output = output
        self.preview = preview
        self.points = []
        self.files = {}
        output.mkdir(parents=True,exist_ok=False)
        for name in ("essential","supporting"):
            (output/name).mkdir()
        if preview:
            preview.mkdir(parents=True,exist_ok=False)

    def find(self,source,**filters):
        return [r for r in self.data[source] if all(r[k]==str(v) for k,v in filters.items())]

    def one(self,source,**filters):
        row, = self.find(source,**filters)
        return row

    def start(self,name,title,note,cols=3,rows=1,methods=MAIN):
        self.name = name
        self.fig, axes = plt.subplots(rows,cols,squeeze=False,figsize=(12 if cols==3 else 10,1.55+3.35*rows))
        fig = self.fig
        fig.subplots_adjust(left=.085,right=.975,bottom=.65/fig.get_figheight(),
                            top=1-1.12/fig.get_figheight(),wspace=.34,hspace=.52)
        fig.text(.045,1-.14/fig.get_figheight(),name[:2]+"    "+title,va="top",weight="bold",fontsize=16)
        fig.text(.045,1-.51/fig.get_figheight(),note,va="top",color="#425772",fontsize=10)
        if methods:
            handles = [Line2D([],[],color=COLORS[m],marker=MARK[m],lw=2,label=NAMES.get(m,m),
                              ls="--" if m.endswith("T") else "-") for m in methods]
            fig.legend(handles=handles,loc="upper right",bbox_to_anchor=(.99,.997),
                       ncol=len(methods),frameon=False,columnspacing=1.1,handlelength=1.6)
        for ax in axes.flat:
            ax.grid(axis="y",linewidth=.7)
        self.axes = list(axes.flat)
        return self.axes

    def finish(self):
        for ax in self.axes:
            if ax.axison and not getattr(self,"signed",False):
                ax.set_ylim(bottom=0)
        section = "essential" if int(self.name[:2]) in (1,2,3,6,10,12,14) else "supporting"
        for ext in ("png","pdf"):
            path = self.output/section/(self.name+"."+ext)
            self.fig.savefig(path,dpi=300,bbox_inches="tight",pad_inches=.16,
                             metadata={"CreationDate":None} if ext=="pdf" else None)
            self.files[path.relative_to(self.output).as_posix()] = sha(path)
        if self.preview:
            self.fig.savefig(self.preview/(self.name+".png"),dpi=72,bbox_inches="tight")
        plt.close(self.fig)

    def log(self,ax,row,key,actual,axis="y"):
        self.points.append(dict(figure=self.name,panel=self.axes.index(ax)+1,axis=axis,
                                source=row["source"],line=row["line"],field=key,artist=float(actual)))

    def curve(self,ax,rows,x,y,m,markers=True):
        rows = sorted(rows,key=lambda r:float(r[x]))
        line, = ax.plot([float(r[x]) for r in rows],[float(r[y]) for r in rows],
                        marker=MARK[m] if markers else None,ms=5.6,color=COLORS[m],
                        lw=2 if markers else 1.55,ls="--" if m.endswith("T") else "-")
        for r,(a,b) in zip(rows,line.get_xydata()):
            self.log(ax,r,x,a,"x")
            self.log(ax,r,y,b)
        ax.set_ylabel(LABEL[y])

    def bars(self,ax,groups,methods,rows,key):
        width = .82/len(methods)
        for i,m in enumerate(methods):
            data = rows[m]
            artists = ax.bar([j+(i-(len(methods)-1)/2)*width for j in range(len(groups))],
                             [float(r[key]) for r in data],width*.94,color=COLORS[m])
            for r,bar in zip(data,artists):
                self.log(ax,r,key,bar.get_height())
        ax.set_xticks(range(len(groups)),groups)
        ax.set_ylabel(LABEL[key])

    def individual(self,ax,rows,key):
        labels = [r["method"] for r in rows]
        bars = ax.bar(labels,[float(r[key]) for r in rows],color=[COLORS[m] for m in labels],width=.73)
        for r,bar in zip(rows,bars):
            self.log(ax,r,key,bar.get_height())
        ax.set_ylabel(LABEL[key])
        ax.bar_label(bars,fmt="%.1f",fontsize=8,padding=3,rotation=45 if len(rows)>5 else 0)
        ax.margins(y=.25)

    def topology(self):
        ax, = self.start("01_reference","Reference network",
             "E01   /   edge labels give propagation delay (ms)   /   capacity is shared in both directions",
             1,methods=[])
        with (self.primary/"E01/workloads.jsonl").open() as src:
            edges = json.loads(next(src))["edges"]
        pos = [(0,0),(1,1),(1,-1),(2,0),(3,1),(3,-1),(4,0),(5,1),(5,-1),(6,0)]
        styles = {100:dict(color="#215984",lw=3),50:dict(color="#bb571c",lw=2,ls="--")}
        for i,j,attr in edges:
            x,y = pos[i]
            u,v = pos[j]
            outer = {i,j}=={7,8}
            xs,ys = ([x,6.55,6.55,u],[y,y,v,v]) if outer else ([x,u],[y,v])
            ax.plot(xs,ys,**styles[attr["capacity"]])
            ax.text(6.55 if outer else (x+u)/2,(y+v)/2,str(attr["delay"]),ha="center",va="center",weight="bold",
                    bbox=dict(boxstyle="round,pad=.2",fc="white",ec="none"))
        for i,(x,y) in enumerate(pos):
            ax.text(x,y,str(i),ha="center",va="center",color="white",weight="bold",
                    bbox=dict(boxstyle="circle,pad=.55",fc=INK,ec="white"))
        ax.set(xlim=(-.25,6.8),ylim=(-1.3,1.3))
        ax.axis("off")
        ax.legend(handles=[Line2D([],[],label=f"{k} Mbps",**v) for k,v in styles.items()],
                  loc="upper center",bbox_to_anchor=(.5,0),ncol=2,frameon=False)
        self.finish()

    def sweep(self,name,title,metrics,noises=(0.,.1,.3),methods=MAIN,secondary=False):
        note = ("E02 secondary   /   dashed lines use tuning winners" if secondary else
                "E01 steady and E02 noisy traffic") + "   /   means of ten seeds per point"
        axes = self.start(name,title,note,len(noises),len(metrics),methods)
        for i,key in enumerate(metrics):
            panels = axes[i*len(noises):(i+1)*len(noises)]
            for ax,noise in zip(panels,noises):
                src = "E02T" if secondary else ("E02" if noise else "E01")
                for m in methods:
                    self.curve(ax,self.find(src,method=m,noise=noise),"scale",key,m)
                ax.set(xticks=SCALES,xlabel="Offered traffic multiplier (×)",title=f"{noise:.0%} noise")
            ceiling = max(ax.get_ylim()[1] for ax in panels)
            for ax in panels:
                ax.set_ylim(top=ceiling)
        self.finish()

    def ablation(self):
        rows = [self.one("E03",scale=2.,noise=.3,method=m) for m in ALL]
        axes = self.start("06_ablation","Nine routing variants","E03   /   "+PRIMARY,methods=[])
        for ax,k in zip(axes,[D,O,R]):
            self.individual(ax,rows,k)
        self.finish()
        axes = self.start("07_tradeoff","Delay and route stability",
                          "E03   /   30% noise   /   mean of ten seeds   /   lower left favors both outcomes",
                          methods=[])
        for ax,s in zip(axes,[1.5,2.,3.]):
            for m in ALL:
                row = self.one("E03",method=m,noise=.3,scale=s)
                artist = ax.scatter(float(row[F]),float(row[D]),c=COLORS[m],marker=MARK[m],s=55)
                x,y = artist.get_offsets()[0]
                self.log(ax,row,F,x,"x")
                self.log(ax,row,D,y)
                offset = {"A":(5,5),"B":(5,5),"C1":(-16,5),"W":(6,-10),
                          "C2":(-18,4),"S":(6,-10),"P":(5,5),"E":(4,-12),"H":(-10,-13)}[m]
                ax.annotate(m,(x,y),xytext=offset,textcoords="offset points",weight="bold",fontsize=9)
            ax.set(xlabel=LABEL[F],ylabel=LABEL[D],title=f"{s:g}× load",xlim=(-.04,1.08))
            ax.margins(y=.15)
        self.finish()

    def sensitivity(self):
        for interval in (False,True):
            if interval:
                name,title,methods = "09_interval","Routing update interval",MAIN[1:]
                settings = [("E06","Update interval (steps)")]
            else:
                name,title,methods = "08_sensitivity","Parameter sensitivity",MAIN[2:]
                settings = [("E04","EMA weight α"),("E05","Hysteresis h")]
            axes = self.start(name,title," + ".join(s[0] for s in settings)+"   /   "+PRIMARY,
                              rows=len(settings),methods=methods)
            for i,(source,label) in enumerate(settings):
                for ax,key in zip(axes[3*i:],(D,R,T if interval else O)):
                    for m in methods:
                        rows = self.find(source,method=m)
                        self.curve(ax,rows,"setting",key,m)
                    ax.set_xticks([float(r["setting"]) for r in rows])
                    ax.set_xlabel(label)
            self.finish()

    def hotspot(self):
        axes = self.start("10_surge","Hotspot response",
                          "E07   /   1.5× load   /   30% noise   /   ten-seed means   /   shaded steps 30–59",
                          2,2)
        for i,key in enumerate(("avg_delay_ms","congested_links_pct")):
            panels = axes[i*2:i*2+2]
            for ax,s in zip(panels,SURGES):
                ax.axvspan(30,60,color="#f8e9c9")
                for m in MAIN:
                    self.curve(ax,self.find("timeline",method=m,surge=s),"step",key,m,False)
                ax.set(xlim=(0,99),xticks=[0,15,30,45,60,75,90],xlabel="Measured step",
                       title="Random flows" if s=="random" else "Localized hotspot")
            ceiling = max(ax.get_ylim()[1] for ax in panels)
            for ax in panels:
                ax.set_ylim(top=ceiling)
        self.finish()
        axes = self.start("11_recovery","Peak congestion and recovery",
                          "E07   /   1.5× load   /   30% noise   /   mean surge peaks and recovery time among successes")
        rows = {m:[self.one("E07",surge=s,method=m) for s in SURGES] for m in MAIN}
        for ax,k in zip(axes,["surge_peak_congestion_pct","recovery_steps_success","recovery_steps"]):
            self.bars(ax,["Random","Localized"],MAIN,rows,k)
        self.finish()

    def networks(self):
        axes = self.start("12_topology","Network size and routing cost",
                          "E08   /   1× load   /   30% noise   /   fixed graph or three graph means per size, ten seeds per graph")
        rows = {m:[self.one("E08",method=m,topology=t,topology_seed="NA" if t=="fixed10" else "across")
                   for t in ("fixed10","ws10","ws20","ws30")] for m in MAIN}
        for ax,k in zip(axes,[D,O,T]):
            self.bars(ax,["Fixed 10","WS 10","WS 20","WS 30"],MAIN,rows,k)
            ax.tick_params(axis="x",labelsize=9)
        self.finish()
        axes = self.start("13_bridge","Unavoidable bottleneck",
                          "E09   /   two steady flows   /   one 100 Mbps link   /   means of ten runs",methods=[])
        for ax,k in zip(axes,[O,X,R]):
            self.individual(ax,[self.one("E09",method=m) for m in MAIN],k)
            if k==R:
                ax.set(ylim=(0,1),yticks=[0,1])
        self.finish()

    def uncertainty(self):
        axes = self.start("15_intervals","Paired differences relative to C2",
                          "E02   /   "+PRIMARY+"   /   baseline minus C2 with descriptive 95% paired t intervals",
                          methods=[])
        for ax,key,unit in zip(axes,[D,C,O],["ms","pp","pp"]):
            ax.axhline(0,color=INK,lw=1)
            for i,m in enumerate(MAIN[:3]):
                r = self.one("paired",family="E02",scale=2.,noise=.3,metric=key,baseline=m,comparison="C2")
                lo,mu,hi = [float(r[k]) for k in ("lower95","mean","upper95")]
                point,_,lines = ax.errorbar(i,mu,yerr=[[mu-lo],[hi-mu]],color=COLORS[m],
                                           capsize=6,fmt="o",lw=2,ms=7)
                self.log(ax,r,"mean",point.get_ydata()[0])
                for end,field in zip(lines[0].get_segments()[0],("lower95","upper95")):
                    self.log(ax,r,field,end[1])
            ax.set(xticks=[0,1,2],xticklabels=MAIN[:3],xlim=(-.5,2.5),xlabel="Baseline",
                   ylabel=LABEL[key].split(" (")[0]+" difference ("+unit+")")
        # Differences can cross zero. Keep Matplotlib's full signed range here.
        self.signed = True
        self.finish()
        self.signed = False

    def grid(self):
        axes = self.start("16_grid","Tuning objective",
                          "T01   /   mean joint rank score across 30 workloads   /   lower is better",2,methods=[])
        for ax,m in zip(axes,["C1","C2"]):
            rows = self.find("scores",method=m)
            alphas = sorted({float(r["alpha"]) for r in rows})
            margins = sorted({float(r["h"]) for r in rows})
            matrix = [[self.one("scores",method=m,alpha=a,h=h) for h in margins] for a in alphas]
            image = ax.imshow([[float(r["mean_J"]) for r in line] for line in matrix],
                              vmin=0,vmax=1,cmap="Blues",aspect="auto")
            ax.grid(False)
            ax.set(title=m,xticks=range(5),xticklabels=margins,yticks=range(5),yticklabels=alphas,
                   xlabel="Hysteresis h",ylabel="EMA weight α")
            for i,line in enumerate(matrix):
                for j,row in enumerate(line):
                    score = image.get_array()[i,j]
                    self.log(ax,row,"mean_J",score,"color")
                    ax.text(j,i,f"{score:.3f}",ha="center",va="center",
                            weight="bold" if row["position"]=="1" else "normal",
                            color="white" if score>.57 else INK)
        self.signed = True
        self.finish()
        self.signed = False

    def draw(self):
        self.topology()
        self.sweep("02_delay","Estimated delay across loads",[D])
        self.sweep("03_congestion","Link-time above 80% capacity",[C])
        self.sweep("04_overload","Overload and excess demand",[O,X])
        self.sweep("05_stability","Route stability across loads",[F,V])
        self.ablation()
        self.sensitivity()
        self.hotspot()
        self.networks()
        self.sweep("14_tuned","Held-out tuning comparison",[D,R],(.1,.3),["C1","C1T","C2","C2T"],True)
        self.uncertainty()
        self.grid()
        table(self.output/"artists.csv",self.points)
        save_json(self.output/"index.json",dict(files=self.files,points=len(self.points),
                                                artists_sha256=sha(self.output/"artists.csv")))
        print(len(self.files),"figure files,",len(self.points),"measured coordinates")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder","primary","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--preview",type=Path)
    Charts(**vars(parser.parse_args())).draw()
