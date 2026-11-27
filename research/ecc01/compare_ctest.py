import sys, json, xml.etree.ElementTree as ET
def cases(path):
    result={}
    for c in ET.parse(path).getroot().iter("testcase"):
        name=c.get("name")
        assert name not in result,name
        result[name]="fail" if c.find("failure") is not None or c.find("error") is not None else "skip" if c.find("skipped") is not None or c.get("status")=="notrun" else "pass"
    assert result,path
    return result
a,b=map(cases,sys.argv[1:])
assert set(a)==set(b),("different registered tests",sorted(set(a)^set(b)))
summary={label:{s:sum(v==s for v in d.values()) for s in ["pass","fail","skip"]} for label,d in [("upstream",a),("candidate",b)]}
changed={k:[a[k],b[k]] for k in a if a[k]!=b[k]}
regressions={k:v for k,v in changed.items() if v[0]=="pass" and v[1]!="pass" or v[1]=="fail"}
print("REGRESSION_SUMMARY "+json.dumps({"counts":summary,"baseline_failures":[k for k,v in a.items() if v=="fail"],"candidate_failures":[k for k,v in b.items() if v=="fail"],"changes":changed,"new_regressions":regressions}),flush=True)
assert not regressions,regressions
# No green claim for failures common to both binaries; report and leave suite red.
assert not any(v=="fail" for v in a.values()) and not any(v=="fail" for v in b.values()),"existing or shared failures require triage"
