import os
import pathlib
import subprocess

runner = pathlib.Path(os.environ["RUNNER_TEMP"])
base, candidate = runner / "upstream", runner / "staging"
samples = sorted((base / "samples").glob("*grib*.tmpl"))
assert samples
def executable(src, name):
    choices = [src/"build"/"bin"/name, src/"build"/"bin"/"Release"/name,
               src/"build"/"bin"/(name+".exe"), src/"build"/"bin"/"Release"/(name+".exe")]
    for p in choices:
        if p.is_file():
            return p
    raise FileNotFoundError(choices)
def run(src, args):
    env = dict(os.environ, ECCODES_DEFINITION_PATH=str(src/"definitions"), ECCODES_SAMPLES_PATH=str(src/"samples"))
    tool = executable(src, "grib_get")
    env["PATH"] = os.pathsep.join([str(tool.parent), str(src/"build"/"lib"), str(src/"build"/"lib"/"Release"), env.get("PATH","")])
    return subprocess.check_output([str(tool), *map(str,args)],env=env)
args = ["-f","-p","edition,centre,tablesVersion,paramId,shortName",*samples]
a,b=run(base,args),run(candidate,args)
assert a==b, "portable template metadata differs"
print("PORTABLE_TEMPLATE_MATCH",len(a.splitlines()))
if os.name!="nt":
    for src in [base,candidate]:
        subprocess.run(["sh", str(candidate/"tests"/"grib_parameter_concept_lookup.sh")],cwd=src/"build"/"tests",check=True)
else:
    print("Windows: custom definitions shell test follows upstream Windows skip convention")
