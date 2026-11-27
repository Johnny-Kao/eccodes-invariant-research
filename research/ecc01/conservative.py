"""Apply the conservative research candidate to pristine upstream sources."""
from pathlib import Path
root=Path("src/eccodes")
def replace(path, old, new):
    p=root/path
    s=p.read_text()
    assert s.count(old)==1,(path,old,s.count(old))
    p.write_text(s.replace(old,new))

copyright=(root/"action/Concept.cc").read_text().split('#include')[0]
(root/"ConceptLookupIndex.h").write_text(copyright+'''#pragma once

#include "grib_api_internal.h"
#include "expression/Long.h"
#include <array>
#include <map>
#include <memory>
#include <typeinfo>
#include <unordered_map>
#include <vector>

namespace eccodes
{

// Only a leading sequence of literal integer comparisons is indexable.
// All other rules retain their position and are evaluated by the original matcher.
class ConceptLookupIndex
{
public:
    using Key = std::array<long, 3>;
    struct Entry
    {
        size_t ordinal;
        grib_concept_value* rule;
    };
    using Entries = std::vector<Entry>;
    static constexpr std::array<const char*, 3> keys = {
        "discipline", "parameterCategory", "parameterNumber"
    };

    explicit ConceptLookupIndex(grib_concept_value* rules)
    {
        size_t ordinal = 0;
        for (auto* rule = rules; rule; rule = rule->next, ++ordinal) {
            Key key{};
            auto* condition = rule->conditions;
            bool eligible = true;
            for (size_t i = 0; i < keys.size(); ++i) {
                if (!condition || !condition->expression ||
                    std::strcmp(condition->name, keys[i]) != 0 ||
                    typeid(*condition->expression) != typeid(expression::Long) ||
                    condition->expression->evaluate_long(nullptr, &key[i]) != GRIB_SUCCESS) {
                    eligible = false;
                    break;
                }
                condition = condition->next;
            }
            if (eligible)
                groups_[key].push_back({ ordinal, rule });
            else
                fallback_.push_back({ ordinal, rule });
        }
    }

    bool empty() const { return groups_.empty(); }
    const Entries& fallback() const { return fallback_; }
    const Entries& candidates(const Key& key) const
    {
        auto it = groups_.find(key);
        static const Entries empty;
        return it == groups_.end() ? empty : it->second;
    }

private:
    std::map<Key, Entries> groups_;
    Entries fallback_;
};

class ConceptLookupCache
{
public:
    const ConceptLookupIndex* get(grib_concept_value* rules)
    {
        auto it = indexes_.find(rules);
        if (it == indexes_.end()) {
            auto index = std::make_unique<ConceptLookupIndex>(rules);
            if (index->empty()) index.reset();
            it = indexes_.emplace(rules, std::move(index)).first;
        }
        return it->second.get();
    }

private:
    std::unordered_map<grib_concept_value*, std::unique_ptr<ConceptLookupIndex>> indexes_;
};

}  // namespace eccodes
'''.replace('#include <array>','#include <array>\n#include <cstring>'))

# One optional pointer per context, not one per parameter rule.
replace("grib_api_internal.h","/* ----------*/\nstruct grib_context","namespace eccodes { class ConceptLookupCache; }\n\n/* ----------*/\nstruct grib_context")
replace("grib_api_internal.h","    int file_pool_max_opened_files;\n};","    int file_pool_max_opened_files;\n    eccodes::ConceptLookupCache* concept_lookup_cache;\n};")
replace("grib_context.cc",'#include "grib_api_internal.h"','#include "grib_api_internal.h"\n#include "ConceptLookupIndex.h"')
replace("grib_context.cc","    DEFAULT_FILE_POOL_MAX_OPENED_FILES /* file_pool_max_opened_files */","    DEFAULT_FILE_POOL_MAX_OPENED_FILES, /* file_pool_max_opened_files */\n    nullptr                           /* concept_lookup_cache       */")
replace("grib_context.cc","    for (i = 0; i < MAX_NUM_CONCEPTS; ++i) {","    delete c->concept_lookup_cache;\n    c->concept_lookup_cache = nullptr;\n\n    for (i = 0; i < MAX_NUM_CONCEPTS; ++i) {")

replace("action/Concept.h","namespace eccodes::action\n{","namespace eccodes { class ConceptLookupIndex; }\n\nnamespace eccodes::action\n{")
replace("action/Concept.h","    grib_concept_value* get_concept(grib_handle* h);","    grib_concept_value* get_concept(grib_handle* h);\n    grib_concept_value* get_concept(grib_handle* h, const ConceptLookupIndex** lookup);")
replace("action/Concept.h","grib_concept_value* action_concept_get_concept(grib_accessor* a);","grib_concept_value* action_concept_get_concept(grib_accessor* a);\ngrib_concept_value* action_concept_get_concept(grib_accessor* a, const eccodes::ConceptLookupIndex** lookup);")
replace("action/Concept.cc",'#include "sync/Mutex.h"','#include "sync/Mutex.h"\n#include "ConceptLookupIndex.h"')
replace("action/Concept.cc","int action_concept_get_nofail(grib_accessor* a)",'''grib_concept_value* action_concept_get_concept(grib_accessor* a, const eccodes::ConceptLookupIndex** lookup)
{
    return static_cast<eccodes::action::Concept*>(a->creator_)->get_concept(a->get_enclosing_handle(), lookup);
}

int action_concept_get_nofail(grib_accessor* a)''')
replace("action/Concept.cc","""    eccodes::sync::LockGuard<eccodes::sync::Mutex> lock(mutex);
    return get_concept_impl(h);""","""    return get_concept(h, nullptr);
}

grib_concept_value* Concept::get_concept(grib_handle* h, const ConceptLookupIndex** lookup)
{
    eccodes::sync::LockGuard<eccodes::sync::Mutex> lock(mutex);
    auto* rules = get_concept_impl(h);
    if (lookup) {
        *lookup = nullptr;
        // Inline definitions belong to the action, not the context's file cache.
        if (rules && !concept_value_) {
            auto*& cache = h->context->concept_lookup_cache;
            if (!cache) cache = new ConceptLookupCache();
            *lookup = cache->get(rules);
        }
    }
    return rules;""")

replace("accessor/Concept.cc",'#include "action/Concept.h"','#include "action/Concept.h"\n#include "ConceptLookupIndex.h"\n#include <algorithm>\n#include <cstring>')
replace("accessor/Concept.cc","""    grib_concept_value* c = action_concept_get_concept(a);
    grib_handle* h = a->get_enclosing_handle();

    // Maps for fast lookup.""","""    const ConceptLookupIndex* lookup = nullptr;
    const bool parameter = std::strcmp(a->name_, "paramId") == 0 ||
                           std::strcmp(a->name_, "shortName") == 0;
    grib_concept_value* c = parameter ? action_concept_get_concept(a, &lookup) :
                                        action_concept_get_concept(a);
    grib_handle* h = a->get_enclosing_handle();

    // Maps for fast lookup.""")
replace("accessor/Concept.cc",'''    while (c) {
        // printf("DEBUG: %s concept=%s while loop c->name=%s\\n", __func__, a->name_, c->name);''','''    auto evaluate = [&](grib_concept_value* c) {''')
replace("accessor/Concept.cc",'''        c = c->next;
    }

    // printf("DEBUG: %s concept=%s final best=%s\\n", __func__, a->name_, best);''','''    };

    // Do not read keys early: the original matcher determines the evaluation
    // order, including the first observation of each memoized integer key.
    size_t ordinal = 0;
    size_t previous_size = 0;
    ConceptLookupIndex::Key key{};
    for (; c; c = c->next, ++ordinal) {
        evaluate(c);
        if (!lookup || present_keys_map.size() == previous_size)
            continue;
        previous_size = present_keys_map.size();
        bool ready = true;
        for (size_t i = 0; i < key.size(); ++i) {
            auto it = present_keys_map.find(ConceptLookupIndex::keys[i]);
            if (it == present_keys_map.end()) {
                ready = false;
                break;
            }
            key[i] = it->second;
        }
        if (!ready) continue;

        // A rule with a different literal prefix would already fail against
        // the original memoized values. Keep fallback rules and tie order.
        const auto& hits = lookup->candidates(key);
        const auto& fallback = lookup->fallback();
        auto after = [ordinal](const ConceptLookupIndex::Entries& entries) {
            return std::upper_bound(entries.begin(), entries.end(), ordinal,
                [](size_t value, const ConceptLookupIndex::Entry& entry) {
                    return value < entry.ordinal;
                });
        };
        auto i = after(hits);
        auto j = after(fallback);
        while (i != hits.end() || j != fallback.end()) {
            if (j == fallback.end() || (i != hits.end() && i->ordinal < j->ordinal))
                evaluate((i++)->rule);
            else
                evaluate((j++)->rule);
        }
        break;
    }

    // printf("DEBUG: %s concept=%s final best=%s\\n", __func__, a->name_, best);''')
