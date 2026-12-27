"""Sequential free-tier run. Original evaluator and scorer stay unchanged."""
import ast
import hashlib
import sys
from pathlib import Path
source_path = Path(__file__).with_name("eval_genie.py")
source = source_path.read_text(encoding="utf-8-sig")
score_node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "score")
assert hashlib.sha256(ast.dump(score_node).encode()).hexdigest() == "4794fe8b4ea6269532a94b37b6b79584a8b1f4e844215daaf735f8b470024048"
# Only execution settings change. Each intent gets a fresh browser/account.
source = source.replace("timeout=170000", "timeout=330000").replace("timeout=175000", "timeout=330000")
source = source.replace('timeout=12000', 'timeout=60000')
source = source.replace("range(0,len(cases),4)", "range(0,len(cases),1)").replace("cases[index:index+4]", "cases[index:index+1]")
exec(compile(source, str(source_path), "exec"), {"__name__":"__main__", "__file__":str(source_path.resolve())})
