#include "eccodes.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>
#include <vector>
#include <cstdint>

struct Result { uint64_t hash=1469598103934665603ULL; size_t count=0; };
static void mix(Result& r, const std::string& s) {
    for (unsigned char c : s) { r.hash ^= c; r.hash *= 1099511628211ULL; }
    r.hash ^= 255; r.hash *= 1099511628211ULL;
}
int main(int argc,char** argv) {
    if(argc<4) return 2;
    int n=std::atoi(argv[1]), repeats=std::atoi(argv[2]);
    auto* ctx=codes_context_get_default();
    std::vector<Result> results(n);
    std::vector<std::thread> workers;
    std::atomic<int> failures{0}, ready{0};
    std::atomic<bool> go{false};
    for(int t=0;t<n;++t) workers.emplace_back([&,t]{
        ready.fetch_add(1);
        while(!go.load()) std::this_thread::yield();
        // Fixed total work, disjoint repetitions; never share a handle.
        for(int repeat=t;repeat<repeats;repeat+=n) for(int j=3;j<argc;++j) {
            FILE* f=std::fopen(argv[j],"rb"); if(!f){++failures;return;}
            int err=0;
            while(auto* h=codes_handle_new_from_file(ctx,f,PRODUCT_GRIB,&err)) {
                long id=0; char name[256]={}; size_t len=sizeof(name);
                int e1=codes_get_long(h,"paramId",&id);
                int e2=codes_get_string(h,"shortName",name,&len);
                if(e1 || e2) ++failures;
                mix(results[t],std::to_string(e1)+":"+std::to_string(id)+":"+std::to_string(e2)+":"+name);
                ++results[t].count;
                codes_handle_delete(h);
            }
            if(err) ++failures;
            std::fclose(f);
        }
    });
    while(ready.load()!=n) std::this_thread::yield();
    go.store(true);
    for(auto& t:workers)t.join();
    for(auto& r:results)std::cout<<r.count<<":"<<r.hash<<"\n";
    // All handles and threads are gone before releasing the owning context.
    codes_context_delete(ctx);
    return failures.load()?1:0;
}
