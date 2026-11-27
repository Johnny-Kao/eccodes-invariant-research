import os, pathlib, subprocess, itertools, json, statistics, time
root=pathlib.Path.cwd()
base=pathlib.Path(os.environ["ECC01_BASE"])
env=dict(os.environ,ECCODES_DEFINITION_PATH=str(root/"definitions"),ECCODES_SAMPLES_PATH=str(root/"samples"))
env.pop("ECC01_INDEX",None)
work=root/"memory-data"
work.mkdir(exist_ok=True)
# Build a bounded corpus from an official GRIB2 template via the unchanged upstream tools.
# Same bytes, same definitions, same input order for both executables.
centres=["ecmf","kwbc","edzw","egrr","lfpw","cnmc","ekmi","eswi"]
versions=[30,33,35]
params=[0,1,2]
parts=[]
for centre,version,param in itertools.product(centres,versions,params):
    part=work/f"{centre}-{version}-{param}.grib2"
    subprocess.run([str(base/"build/bin/grib_set"),"-s",f"centre={centre},subCentre=0,tablesVersion={version},discipline=0,parameterCategory=0,parameterNumber={param}",str(root/"samples/GRIB2.tmpl"),str(part)],env=env,check=True)
    parts.append(part)
warm=work/"warm.grib2"
full=work/"full.grib2"
warm.write_bytes(b"".join(p.read_bytes() for p in parts if p.name.startswith("ecmf-33-")))
full.write_bytes(b"".join(p.read_bytes() for p in parts))
keys="centre,tablesVersion,conceptsDir1,conceptsDir2,paramIdFilename,shortNameFilename,MTG2Switch,paramId,shortName"
outputs=[]
for src in [base,root]:
    out=subprocess.check_output([str(src/"build/bin/grib_get"),"-p",keys,str(full)],env=env,text=True)
    outputs.append(out)
assert outputs[0]==outputs[1],"corpus metadata differs"
rows=[x.split() for x in outputs[0].splitlines()]
assert len(rows)==len(parts),len(rows)
assert len({r[0] for r in rows})==len(centres)
assert len({r[1] for r in rows})==len(versions)
assert len({tuple(r[2:6]) for r in rows})>1,"no distinct concept table combinations"
assert len({r[4] for r in rows})>1,"no parameter filename transition exercised"
print("CORPUS",json.dumps({"messages":len(rows),"centres":sorted({r[0] for r in rows}),"versions":sorted({r[1] for r in rows}),"resolved_table_combinations":sorted({tuple(r[2:7]) for r in rows})}),flush=True)
(work/"corpus-metadata.txt").write_text(outputs[0])
n=int(os.environ["ECC01_MEMORY_THREADS"])
repeats=64
fields=["phase","epoch","messages","digest","rss_kib","pss_kib","private_dirty_kib","peak_rss_kib","user_s","system_s"]
runs={}
for label,src in [("upstream",base),("candidate",root)]:
    start=time.monotonic()
    records=[]
    with (work/(label+".log")).open("w") as log, subprocess.Popen([str(src/"ecc01-memory-test"),str(n),str(repeats),str(warm),str(full)],env=env,stdout=subprocess.PIPE,text=True) as proc:
        for line in proc.stdout:
            log.write(line);log.flush()
            if line.startswith("MEM "):
                vals=line.split()[1:]
                r=dict(zip(fields,[vals[0],*map(int,vals[1:8]),*map(float,vals[8:])]))
                records.append(r)
                print(label,line.strip(),flush=True)
        assert proc.wait()==0,label
    assert len(records)==63,(label,len(records))
    assert all(r["rss_kib"]>0 and r["pss_kib"]>0 for r in records)
    runs[label]=records
    print("RUNTIME",label,time.monotonic()-start,flush=True)
assert [(r["phase"],r["messages"],r["digest"]) for r in runs["upstream"]]==[(r["phase"],r["messages"],r["digest"]) for r in runs["candidate"]],"native output differs"
def summary(records):
    s=[r for r in records if r["phase"]=="steady"]
    def stats(key):
        early=statistics.median(r[key] for r in s[:10])
        late=statistics.median(r[key] for r in s[-10:])
        return {"early_kib":early,"late_kib":late,"growth_kib":late-early,"peak_kib":max(r[key] for r in s)}
    return {"messages":sum(r["messages"] for r in records),"rss":stats("rss_kib"),"pss":stats("pss_kib"),"private_dirty":stats("private_dirty_kib"),"after_join_kib":records[-2]["rss_kib"],"after_release_kib":records[-1]["rss_kib"],"cpu_s":records[-1]["user_s"]+records[-1]["system_s"]}
a,b=summary(runs["upstream"]),summary(runs["candidate"])
print("MEMORY_SUMMARY "+json.dumps({"threads":n,"upstream":a,"candidate":b}),flush=True)
# A deliberately conservative screening gate, not a proof of absence of all leaks.
# Compare the steady-state drift to baseline; allocator retention is not itself a leak.
for key in ["rss","pss","private_dirty"]:
    limit=max(2048,a[key]["growth_kib"]+1024)
    assert b[key]["growth_kib"]<=limit,(key,b[key],limit)
print("STEADY_STATE_GATE PASS",flush=True)
