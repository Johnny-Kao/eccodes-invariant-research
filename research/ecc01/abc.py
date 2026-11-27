import os, pathlib, subprocess, tempfile, json, statistics
root=pathlib.Path.cwd()
env=dict(os.environ,ECCODES_DEFINITION_PATH=str(root/"definitions"),ECCODES_SAMPLES_PATH=str(root/"samples"))
env.pop("ECC01_INDEX",None)
files=sorted(pathlib.Path("research-data").glob("*.grib2"))
assert files
modes={"A":None,"B":"1","C":"shared"}
fields=["wall_s","user_s","system_s","rss_kib","minor_faults","major_faults","involuntary","voluntary"]
def run(mode,cmd):
    e=env.copy()
    if modes[mode]:e["ECC01_INDEX"]=modes[mode]
    with tempfile.TemporaryDirectory() as tmp:
        f=pathlib.Path(tmp)/"time.csv"
        p=subprocess.run(["/usr/bin/time","-f","%e,%U,%S,%M,%R,%F,%c,%w","-o",str(f),*map(str,cmd)],env=e,capture_output=True)
        if p.returncode:
            print("FAILED",mode,p.returncode,p.stderr.decode(errors="replace")[-3000:],flush=True)
            p.check_returncode()
        d=dict(zip(fields,map(float,f.read_text().strip().split(","))))
        d["cpu_s"]=d["user_s"]+d["system_s"]
        return d,p.stdout
def measure(label,cmd,trials):
    rows={m:[] for m in modes}
    for i in range(trials):
        outputs={}
        for m in list(modes)[i%3:]+list(modes)[:i%3]:
            d,o=run(m,cmd)
            rows[m].append(d);outputs[m]=o
        assert outputs["A"]==outputs["B"]==outputs["C"],label
    median={m:{k:statistics.median([x[k] for x in v]) for k in v[0]} for m,v in rows.items()}
    print("ABC "+json.dumps({"workload":label,"median":median,"raw":rows}),flush=True)
    return median
exe=root/"build/bin/grib_get"
measure("cli-grib2",[exe,"-p","paramId,shortName",*(files*30)],3)
measure("cold-cli",[exe,"-p","paramId,shortName",files[0]],5)
# CLI compatibility across all previously tested official templates and fixtures.
allfiles=sorted(pathlib.Path("research-data").glob("*.grib*"))
samples=sorted(pathlib.Path("samples").glob("*grib*.tmpl"))
measure("compatibility-cli",[exe,"-f","-p","edition,centre,tablesVersion,paramId,shortName",*allfiles,*samples],1)
if os.environ.get("ECC01_THREADS")=="1":
    for n in [1,2,4,8,16]:
        measure("threads-"+str(n),[root/"ecc01-thread-test",str(n),"32",*files],3)
