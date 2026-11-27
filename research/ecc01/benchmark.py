import os, pathlib, subprocess, time, statistics, json, hashlib
root=pathlib.Path.cwd()
exe=root/"build/bin/grib_get"
env=dict(os.environ,ECCODES_DEFINITION_PATH=str(root/"definitions"),ECCODES_SAMPLES_PATH=str(root/"samples"))
env.pop("ECC01_INDEX",None)
keys="edition,centre,tablesVersion,discipline,parameterCategory,parameterNumber,paramId,shortName"
files=sorted(pathlib.Path("research-data").glob("*.grib*"))
samples=sorted(pathlib.Path("samples").glob("*grib*.tmpl"))
if not files: raise RuntimeError("No official regression fixtures downloaded")
def run(mode,inputs):
    e=env.copy()
    if mode: e["ECC01_INDEX"]="1"
    start=time.perf_counter()
    p=subprocess.run([str(exe),"-f","-p",keys,*map(str,inputs)],env=e,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    return time.perf_counter()-start,p.stdout,p.stderr
for label,inputs in [("official-fixtures",files),("templates",samples)]:
    a=run(False,inputs); b=run(True,inputs)
    assert a[1]==b[1],f"Mismatch: {label}"
    print(label,"rows",len(a[1].splitlines()),"sha256",hashlib.sha256(a[1]).hexdigest(),flush=True)
    print(b[2].decode(errors="replace")[:4000],flush=True)
    if label == "official-fixtures":
        import re
        counts=[int(n) for n in re.findall(rb"ECC01 index: (\d+) groups",b[2])]
        assert any(n>0 for n in counts), "No populated native index exercised"
# Repeat representative upstream fixtures in the same CLI process; not a production trace.
batch=files*30
times={False:[],True:[]}
for i in range(6):
    a,b=(False,True) if i%2==0 else (True,False)
    x=run(a,batch); y=run(b,batch)
    assert x[1]==y[1]
    times[a].append(x[0]);times[b].append(y[0])
print(json.dumps({"fixture_files":[str(x) for x in files],"messages_per_trial":len(x[1].splitlines()),"baseline_seconds":times[False],"prototype_seconds":times[True],"median_baseline":statistics.median(times[False]),"median_prototype":statistics.median(times[True])},indent=2))
