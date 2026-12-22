"""Small hand-checkable examples of Phase 5 statistical and evidence rules."""
from itertools import product
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4
from unittest import TestCase

from analyze_campaign import describe, paired
from campaign_plan import GRID
from research_data import campaign, number, records, save_json, sha, table
from select_parameters import midranks, rank_group, WEIGHTS


class AnalysisTests(TestCase):
    def output_folder(self):
        # Match test_campaign's inherited Windows ACLs in restricted environments.
        folder = Path(gettempdir()) / ("analysis-test-" + uuid4().hex)
        folder.mkdir()
        self.addCleanup(folder.rmdir)
        return folder

    def test_run_statistics(self):
        self.assertEqual(describe([1,None,3,5]),
                         dict(total=4,n=3,mean=3,median=3,sd=2,minimum=1,maximum=5))

    def test_unobserved_times(self):
        self.assertIsNone(describe([None]*10)["mean"])
        self.assertEqual(describe([0,None])["mean"],0)
        self.assertIsNone(describe([0,None])["sd"])

    def test_paired_reordered_graphs(self):
        stats = paired({"a":2,"b":4,"c":6},{"c":3,"a":1,"b":2})
        self.assertEqual((stats["mean"],stats["sd"],stats["relative_pct"]),(2,1,50))
        self.assertAlmostEqual(stats["lower95"],2-4.302653/3**.5)
        self.assertAlmostEqual(stats["upper95"],2+4.302653/3**.5)

    def test_zero_reference_and_sign(self):
        stats = paired(dict.fromkeys(range(10),0),dict.fromkeys(range(10),5))
        self.assertIsNone(stats["relative_pct"])
        self.assertEqual(stats["lower95"],-5)

    def test_missing_pair(self):
        with self.assertRaises(ValueError):
            paired({1:1},{2:1})
        self.assertEqual(paired({1:1,2:None},{1:0,2:2})["n"],1)
        self.assertIsNone(paired({1:None},{1:10})["relative_pct"])

    def test_rank_ties(self):
        self.assertEqual(midranks([4,0,0,4,2]),[4.5,1.5,1.5,4.5,3])

    def candidates(self):
        return [dict(method=m,alpha=a,h=h,**dict.fromkeys(WEIGHTS,"2"))
                for m,a,h in product(("C1","C2"),GRID["alpha"],GRID["h"])]

    def test_joint_weights(self):
        rows = self.candidates()
        rows[0]["mean_delay_ms"]="1"
        rank_group(rows)
        self.assertEqual(rows[0]["J"],.35)
        self.assertEqual(rows[49]["rank_mean_delay_ms"],26)

    def test_reject_incomplete_grid(self):
        rows = self.candidates()
        with self.assertRaises(ValueError):
            rank_group(rows[:-1])
        with self.assertRaises(ValueError):
            rank_group(rows[:-1]+[rows[0]])
        rows[0]["mean_delay_ms"]="NA"
        with self.assertRaises(ValueError):
            rank_group(rows)

    def test_nonfinite_input(self):
        for x in ("inf","nan",""):
            with self.assertRaises(ValueError):
                number(x)

    def test_exclusive_table(self):
        file = self.output_folder()/"out.csv"
        self.addCleanup(file.unlink,missing_ok=True)
        table(file,[dict(x=None)])
        with self.assertRaises(FileExistsError):
            table(file,[dict(x=0)])
        self.assertEqual(list(records(file)),[dict(x="NA")])

    def test_corrupt_artifact_and_wrong_mode(self):
        folder = self.output_folder()
        data = folder/"runs.csv"
        self.addCleanup(data.unlink,missing_ok=True)
        self.addCleanup((folder/"manifest.json").unlink,missing_ok=True)
        data.write_bytes(b"before")
        save_json(folder/"manifest.json",dict(mode="evaluation",comparison="primary",
                  campaign_id=folder.name,artifacts_sha256={"runs.csv":sha(data)}))
        data.write_bytes(b"after")
        with self.assertRaisesRegex(ValueError,"Wrong campaign"):
            campaign(folder,"smoke","primary")
        with self.assertRaisesRegex(ValueError,"Artifact changed"):
            campaign(folder,"evaluation","primary")
