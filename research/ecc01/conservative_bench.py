import os, pathlib, subprocess, tempfile, json, statistics
root=pathlib.Path.cwd()
base=pathlib.Path(os.environ["ECC01_BASE"])
files=sorted((root/"research-data").glob("*.grib2"))
allfiles=sorted((root/"research-data").glob("*.grib*"))
samples=sorted((root/"samples").glob("*grib*.tmpl"))
assert files and samples
fields=["wall_s","user_s","system_s","rss_kib","minor_faults","major_faults","involuntary","voluntary"]
def run(src,tool,args,overlay=None):
    e=dict(os.environ,ECCODES_DEFINITION_PATH=str(root/"definitions"),ECCODES_SAMPLES_PATH=str(root/"samples"))
    if overlay:e["ECCODES_DEFINITION_PATH"]=str(overlay)+":"+e["ECCODES_DEFINITION_PATH"]
    e.pop("ECC01_INDEX",None)
    with tempfile.TemporaryDirectory() as tmp:
        f=pathlib.Path(tmp)/"time.csv"
        cmd=[str(src/tool),*map(str,args)]
        p=subprocess.run(["/usr/bin/time","-f","%e,%U,%S,%M,%R,%F,%c,%w","-o",str(f),*cmd],env=e,capture_output=True)
        if p.returncode:
            print("FAILED",src,cmd[:4],p.returncode,p.stderr.decode(errors="replace")[-3000:],flush=True)
            p.check_returncode()
        d=dict(zip(fields,map(float,f.read_text().strip().split(","))))
        d["cpu_s"]=d["user_s"]+d["system_s"]
        return d,p.stdout
def measure(label,tool,args,trials=3,overlay=None):
    rows={"upstream":[],"candidate":[]}
    for i in range(trials):
        outputs={}
        order=[("upstream",base),("candidate",root)]
        for name,src in (order if i%2==0 else order[::-1]):
            d,o=run(src,tool,args,overlay)
            rows[name].append(d);outputs[name]=o
        assert outputs["upstream"]==outputs["candidate"],label
    med={m:{k:statistics.median([x[k] for x in v]) for k in v[0]} for m,v in rows.items()}
    print("CONSERVATIVE "+json.dumps({"workload":label,"median":med,"raw":rows}),flush=True)
    return outputs["upstream"]
tool="build/bin/grib_get"
measure("grib2-batch",tool,["-p","paramId,shortName",*(files*30)])
measure("cold",tool,["-p","paramId,shortName",files[0]],5)
measure("grib1-control",tool,["-p","paramId,shortName",*([f for f in allfiles if f.suffix==".grib1"]*30)])
measure("compatibility",tool,["-f","-p","edition,centre,tablesVersion,paramId,shortName",*allfiles,*samples],1)
# Use an isolated overlay; no source definitions are edited.
# Mix indexed prefixes, reordered conditions, fallback and equal-score matches.
with tempfile.TemporaryDirectory() as td:
    overlay=pathlib.Path(td)/"defs"
    msg=pathlib.Path(td)/"message.grib2"
    e=dict(os.environ,ECCODES_DEFINITION_PATH=str(root/"definitions"),ECCODES_SAMPLES_PATH=str(root/"samples"))
    subprocess.run([str(base/"build/bin/grib_set"),"-s","centre=ecmf,tablesVersion=35,discipline=0,parameterCategory=0,parameterNumber=0",str(root/"samples/GRIB2.tmpl"),str(msg)],env=e,check=True)
    for field,prefix in [("paramId","987"),("shortName","ecc_test_")]:
        rules=[
            (prefix+"001","discipline=1; parameterCategory=0; parameterNumber=0;"),
            (prefix+"002","discipline=0; parameterCategory=0; parameterNumber=0;"),
            (prefix+"003","parameterNumber=0; discipline=0; parameterCategory=0;"),
            (prefix+"004","discipline=0; parameterCategory=0; parameterNumber=0;"),
            (prefix+"005","discipline=0; parameterCategory=1; parameterNumber=0;"),
        ]
        content="\n".join(f"'{name}' = {{ {conds} }}" for name,conds in rules)+"\n"
        for folder in [overlay/"grib2",overlay/"grib2/localConcepts/ecmf"]:
            folder.mkdir(parents=True,exist_ok=True)
            for suffix in [".def",".lte33.def",".chemsplit.def"]:
                (folder/(field+suffix)).write_text(content)
    out=measure("custom-rules",tool,["-p","paramId,shortName",msg],1,overlay).decode().strip()
    assert "987004" in out and "ecc_test_004" in out,("custom rules not exercised or unexpected tie semantics",out)
if os.environ.get("ECC01_THREADS")=="1":
    for n in [1,2,4,8,16]:
        measure("threads-"+str(n),"ecc01-thread-test",[str(n),"32",*files])
