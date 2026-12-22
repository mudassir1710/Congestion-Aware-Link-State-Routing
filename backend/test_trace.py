"""Run from the original repository root: python -m unittest backend.test_trace -v."""
import unittest
from fastapi.testclient import TestClient
from backend.main import app
from backend.trace import CODES, workload, trace, run
from simulate import simulate

class TraceTests(unittest.TestCase):
    def test_exact_parity(self):
        for scenario,scale,noise in [('reference',2,.3),('reference',3,.1),('bottleneck',1,0)]:
            for seed in [101,105,110]:
                graph,base,traffic,_,case=workload(scenario,seed,scale,noise,100)
                for code,method in CODES.items():
                    for alpha,h,interval in [(.3,.1,1),(1,.2,5)]:
                        with self.subTest(scenario=scenario,seed=seed,method=code,alpha=alpha):
                            frames=trace(graph,traffic,method,alpha,h,case['order_seed'],interval)
                            original=simulate(graph,base,scale,len(traffic),method,alpha,h,seed=case['noise_seed'],traffic_history=traffic,order_seed=case['order_seed'],update_interval=interval)
                            self.assertEqual([f['metrics'] for f in frames],list(original))
    def test_single_link_no_detour(self):
        d=run('bottleneck',101,1,0,25,list(CODES))
        for result in d['methods'].values():
            self.assertEqual(result['summary']['changes'],0)
            self.assertEqual(result['summary']['overloaded'],100)
            self.assertAlmostEqual(result['summary']['delay'],200)
    def test_api_validation(self):
        client=TestClient(app)
        self.assertEqual(client.get('/health').status_code,200)
        payload=client.post('/api/simulate',json={'steps':25})
        self.assertEqual(payload.status_code,200)
        self.assertEqual(len(payload.json()['methods']['C2']['frames']),25)
        self.assertEqual(client.post('/api/simulate',json={'steps':1000}).status_code,422)
        self.assertEqual(client.post('/api/simulate',json={'methods':['A','A']}).status_code,422)
