"""Extend the first research prototype with rule-list-owned shared indexes."""
from pathlib import Path
import runpy
runpy.run_path("research/ecc01/prototype.py")
root=Path("src/eccodes")
def replace(path, old, new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1,(path,old,s.count(old))
    p.write_text(s.replace(old,new))
a=root/"accessor/Concept.cc"
s=a.read_text()
start=s.index("using Rule =")
end=s.index("\nstatic const char* concept_evaluate",start)
index=s[start:end].replace("struct ResearchIndex","struct grib_concept_lookup_index").replace("explicit ResearchIndex(","explicit grib_concept_lookup_index(")
index=index.replace("using Rule =","using Rule =")
header="""#pragma once
#include "grib_api_internal.h"
#include <array>
#include <vector>
#include <map>
#include <cstring>
#include <cstdlib>
#include <utility>

inline bool ecc01_shared_enabled()
{
    const char* mode = std::getenv("ECC01_INDEX");
    return mode && std::strcmp(mode, "shared") == 0;
}

inline bool ecc01_target(const char* name)
{
    return std::strcmp(name, "paramId") == 0 || std::strcmp(name, "shortName") == 0;
}

"""+index+"\n"
(root/"grib_concept_lookup_index.h").write_text(header)
s=s[:start]+"using ResearchIndex = grib_concept_lookup_index;\n"+s[end:]
s=s.replace('#include "action/Concept.h"','#include "action/Concept.h"\n#include "grib_concept_lookup_index.h"')
s=s.replace('    static const bool enabled = std::getenv("ECC01_INDEX") != nullptr;', '    static const bool enabled = std::getenv("ECC01_INDEX") != nullptr;\n    static const bool shared = ecc01_shared_enabled();')
s=s.replace('        (std::strcmp(a->name_, "paramId") == 0 || std::strcmp(a->name_, "shortName") == 0)) {','        ecc01_target(a->name_) && (!shared || c->lookup_index)) {')
old="""            static thread_local std::unordered_map<grib_concept_value*, ResearchIndex> indexes;
            auto it = indexes.find(c);
            if (it == indexes.end()) {
                it = indexes.try_emplace(c, c, h).first;
                std::fprintf(stderr, "ECC01 index: %zu groups, %zu fallback rules\n", it->second.groups.size(), it->second.fallback.size());
            }
            const auto& index = it->second;"""
# Python ordinary triple quoted string needs literal backslash-n for the C++ line.
old=old.replace("rules\n\",","rules\\n\",")
assert s.count(old)==1
s=s.replace(old,"""            const ResearchIndex* lookup = c->lookup_index;
            if (!shared) {
                static thread_local std::unordered_map<grib_concept_value*, ResearchIndex> indexes;
                auto it = indexes.find(c);
                if (it == indexes.end()) {
                    it = indexes.try_emplace(c, c, h).first;
                }
                lookup = &it->second;
            }
            const auto& index = *lookup;""")
a.write_text(s)
replace("grib_api_internal.h","typedef struct grib_concept_value grib_concept_value;","struct grib_concept_lookup_index;\ntypedef struct grib_concept_value grib_concept_value;")
replace("grib_api_internal.h","    grib_concept_condition* conditions;\n    grib_trie* index;","    grib_concept_condition* conditions;\n    grib_trie* index;\n    grib_concept_lookup_index* lookup_index; // Owned by the list head")
replace("grib_concept.cc",'#include "grib_api_internal.h"','#include "grib_api_internal.h"\n#include "grib_concept_lookup_index.h"')
replace("grib_concept.cc","    grib_concept_condition* e = v->conditions;","    delete v->lookup_index;\n    grib_concept_condition* e = v->conditions;")
replace("action/Concept.cc",'#include "sync/Mutex.h"','#include "sync/Mutex.h"\n#include "grib_concept_lookup_index.h"')
replace("action/Concept.cc","    return get_concept_impl(h);",'''    auto* rules = get_concept_impl(h);
    static const bool shared = ecc01_shared_enabled();
    // The existing Concept lock publishes the immutable index. The list owns it.
    if (shared && rules && !rules->lookup_index && ecc01_target(name_)) {
        // Only build for GRIB2 lists. GRIB1 uses the original path.
        long edition = 0;
        if (grib_get_long(h, "edition", &edition) == GRIB_SUCCESS && edition == 2) {
            rules->lookup_index = new grib_concept_lookup_index(rules, h);
        }
    }
    return rules;''')
