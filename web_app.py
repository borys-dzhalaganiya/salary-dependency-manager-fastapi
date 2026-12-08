from pathlib import Path
from tempfile import TemporaryDirectory
import ast
import math
import operator
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from controllers.salary_controller import SalaryController
from models.dependency import Dependency
from utils.csv_storage import save_state, load_state
from utils.validation import validate_position_name

app = FastAPI(title='Salary Dependency Manager')
ROOT = Path(__file__).parent
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

def evaluate(formula, s, b):
    if len(formula) > 200:
        raise ValueError('Формула надто довга')
    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float): return node.value
        if isinstance(node, ast.Name) and node.id in ('S', 'B'): return {'S': s, 'B': b}[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in OPS: return OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)): return (1 if isinstance(node.op, ast.UAdd) else -1)*walk(node.operand)
        raise ValueError('Дозволені лише числа, S, B та + - * /')
    result = float(walk(ast.parse(formula.strip(), mode='eval').body))
    if not math.isfinite(result): raise ValueError('Некоректний результат')
    return result

class Level(BaseModel):
    from_position: str | None = None
    from_level: int | None = None
    formula_salary: str = '0'
    formula_bonus: str = '0'
    base_salary: float = 0
    bonus: float = 0

class State(BaseModel):
    positions: dict[str, list[Level]]

def build(state):
    c = SalaryController()
    for name, levels in state.positions.items():
        if not name.strip() or not validate_position_name(name)[0] or len(levels) != 4: raise ValueError('Некоректна посада або кількість рівнів')
        c.add_position(name)
        c.positions[name].levels = [x.model_dump() for x in levels]
    done, active = set(), set()
    def calc(name, level):
        key = (name, level)
        if key in active: raise ValueError('Циклічна залежність')
        if key in done: return c.positions[name].levels[level-1]
        if name not in c.positions or not 1 <= level <= 4: raise ValueError('Некоректне джерело залежності')
        active.add(key)
        d = c.positions[name].levels[level-1]
        source, sl = d['from_position'], d['from_level']
        if bool(source) != (sl is not None): raise ValueError('Вкажіть стартову посаду та рівень')
        s = b = 0
        if source:
            src = calc(source, sl); s, b = src['base_salary'], src['bonus']
            c.dependencies.append(Dependency(source, sl, name, level, d['formula_salary'], d['formula_bonus']))
        d['base_salary'] = evaluate(d['formula_salary'] or str(d['base_salary']), s, b)
        d['bonus'] = evaluate(d['formula_bonus'] or str(d['bonus']), s, b)
        active.remove(key); done.add(key)
        return d
    for name in c.positions:
        for level in range(1,5): calc(name, level)
    return c

def state_of(c): return {'positions': {name: p.levels for name,p in c.positions.items()}}

@app.get('/')
def index(): return FileResponse(ROOT/'static/index.html')

@app.post('/api/calculate')
def calculate(state: State):
    try: return state_of(build(state))
    except Exception as e: raise HTTPException(400, str(e)) from e

@app.post('/api/export')
def export(state: State):
    try:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'salary.csv'; save_state(path, build(state)); data = path.read_bytes()
        return Response(data, media_type='text/csv', headers={'Content-Disposition':'attachment; filename=salary.csv'})
    except Exception as e: raise HTTPException(400, str(e)) from e

@app.post('/api/import')
async def import_csv(request: Request):
    try:
        data = await request.body()
        if len(data)>2_000_000: raise ValueError('Файл надто великий')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'salary.csv'; path.write_bytes(data); c=SalaryController(); load_state(path,c)
        return state_of(build(State(**state_of(c))))
    except Exception as e: raise HTTPException(400, str(e)) from e
