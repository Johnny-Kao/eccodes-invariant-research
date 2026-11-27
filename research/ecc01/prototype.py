"""Build a process-scoped research prototype. Not an upstream-ready patch."""
from pathlib import Path
p=Path("src/eccodes/accessor/Concept.cc")
s=p.read_text()
s=s.replace("#include <map>", "#include <map>\n#include <array>\n#include <vector>\n#include <cstdlib>\n#include <cstring>\n#include <cstdio>\n#include <algorithm>")
anchor="static const char* concept_evaluate(grib_accessor* a)"
assert s.count(anchor)==1
s=s.replace(anchor, r'''
// Research-only cache: immutable concept lists in a single CLI process.
// Context reset, definition reload and multithreaded lifecycle are NOT validated.
using Rule = std::pair<size_t, grib_concept_value*>;
using Triplet = std::array<long, 3>;
struct ResearchIndex {
    std::map<Triplet, std::vector<Rule>> groups;
    std::vector<Rule> fallback;
    explicit ResearchIndex(grib_concept_value* first, grib_handle* h) {
        size_t ordinal = 0;
        const char* keys[] = {"discipline", "parameterCategory", "parameterNumber"};
        for (auto* rule = first; rule; rule = rule->next, ++ordinal) {
            Triplet key{};
            auto* cond = rule->conditions;
            bool eligible = true;
            for (size_t i=0; i<3; ++i) {
                if (!cond || !cond->expression ||
                    std::strcmp(cond->name, keys[i]) != 0 ||
                    std::strcmp(cond->expression->class_name(), "long") != 0 ||
                    cond->expression->evaluate_long(h, &key[i]) != GRIB_SUCCESS) {
                    eligible = false;
                    break;
                }
                cond = cond->next;
            }
            if (eligible) groups[key].emplace_back(ordinal, rule);
            else fallback.emplace_back(ordinal, rule);
        }
    }
};

static const char* concept_evaluate(grib_accessor* a)''')
old='''    while (c) {
        // printf("DEBUG: %s concept=%s while loop c->name=%s\\n", __func__, a->name_, c->name);'''
assert s.count(old)==1
s=s.replace(old,'''    auto evaluate = [&](grib_concept_value* c) {
        // Original scoring and last-match-wins tie semantics. ''')
end='''        c = c->next;
    }

    // printf("DEBUG: %s concept=%s final best=%s\\n", __func__, a->name_, best);'''
assert s.count(end)==1
s=s.replace(end, r'''    };

    static const bool enabled = std::getenv("ECC01_INDEX") != nullptr;
    bool used_index = false;
    if (enabled && c &&
        (std::strcmp(a->name_, "paramId") == 0 || std::strcmp(a->name_, "shortName") == 0)) {
        Triplet key{};
        const char* keys[] = {"discipline", "parameterCategory", "parameterNumber"};
        bool ok = true;
        for (size_t i=0; i<3; ++i) {
            if (grib_get_long_memoize(h, keys[i], &key[i], present_keys_map, absent_keys_map) != GRIB_SUCCESS) {
                ok = false;
                break;
            }
        }
        if (ok) {
            static thread_local std::unordered_map<grib_concept_value*, ResearchIndex> indexes;
            auto it = indexes.find(c);
            if (it == indexes.end()) {
                it = indexes.try_emplace(c, c, h).first;
                std::fprintf(stderr, "ECC01 index: %zu groups, %zu fallback rules\n", it->second.groups.size(), it->second.fallback.size());
            }
            const auto& index = it->second;
            const auto group = index.groups.find(key);
            const std::vector<Rule> empty;
            const auto& hits = group == index.groups.end() ? empty : group->second;
            size_t i = 0, j = 0;
            while (i < hits.size() || j < index.fallback.size()) {
                if (j == index.fallback.size() ||
                    (i < hits.size() && hits[i].first < index.fallback[j].first))
                    evaluate(hits[i++].second);
                else
                    evaluate(index.fallback[j++].second);
            }
            used_index = true;
        }
    }
    if (!used_index)
        for (; c; c = c->next) evaluate(c);

    // printf("DEBUG: %s concept=%s final best=%s\\n", __func__, a->name_, best);''')
p.write_text(s)
