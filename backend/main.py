"""FastAPI transport for a bounded, stateless simulation."""
import os
from typing import Literal
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from backend.trace import run

app=FastAPI(title='RouteFlow simulation API', version='1.0.0')
origins=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:4173','http://127.0.0.1:4173']
origins.extend(o.strip().rstrip('/') for o in os.getenv('FRONTEND_ORIGIN','').split(',') if o.strip())
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST'],allow_headers=['Content-Type'])

class SimulationRequest(BaseModel):
    scenario: Literal['reference','bottleneck']='reference'
    seed: int=Field(101,ge=101,le=110)
    scale: float=Field(2,ge=.5,le=3)
    noise: float=Field(.3,ge=0,le=.3)
    steps: int=Field(100,ge=1,le=100)
    methods: list[Literal['A','B','C1','C2','W']]=Field(default_factory=lambda:['A','B','C1','C2'],min_length=1,max_length=5)
    alpha: float=Field(.3,gt=0,le=1)
    h: float=Field(.1,ge=0,le=.3)
    interval: Literal[1,2,5,10]=1
    @field_validator('methods')
    @classmethod
    def unique(cls, values):
        if len(set(values))!=len(values): raise ValueError('Choose distinct routing methods')
        return values

@app.get('/health')
def health(): return {'status':'ok','engine':'published Python routing functions'}

@app.post('/api/simulate')
def simulate(request: SimulationRequest):
    return run(**request.model_dump())
