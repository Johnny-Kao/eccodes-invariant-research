// Long-lived GRIB metadata reader. Separate handles and FILEs per worker.
#include "eccodes.h"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <sys/resource.h>

struct Result {
    uint64_t hash = 1469598103934665603ULL;
    size_t count = 0;
};
static void mix(Result& r, const std::string& value)
{
    for (unsigned char c : value) { r.hash ^= c; r.hash *= 1099511628211ULL; }
    r.hash ^= 255; r.hash *= 1099511628211ULL;
}

static long metric(const char* path, const char* name)
{
    std::ifstream f(path);
    std::string line;
    const std::string prefix = std::string(name) + ":";
    while (std::getline(f, line)) {
        if (line.compare(0, prefix.size(), prefix) == 0)
            return std::strtol(line.c_str() + prefix.size(), nullptr, 10);
    }
    return -1;
}

static void report(const char* phase, int epoch, const std::vector<Result>& results)
{
    size_t count = 0;
    uint64_t hash = 1469598103934665603ULL;
    for (const auto& r : results) { count += r.count; hash ^= r.hash; hash *= 1099511628211ULL; }
    struct rusage usage{};
    getrusage(RUSAGE_SELF, &usage);
    std::cout << "MEM " << phase << " " << epoch << " " << count << " " << hash
              << " " << metric("/proc/self/status", "VmRSS")
              << " " << metric("/proc/self/smaps_rollup", "Pss")
              << " " << metric("/proc/self/smaps_rollup", "Private_Dirty")
              << " " << usage.ru_maxrss
              << " " << usage.ru_utime.tv_sec + usage.ru_utime.tv_usec / 1e6
              << " " << usage.ru_stime.tv_sec + usage.ru_stime.tv_usec / 1e6
              << std::endl;
}

int main(int argc, char** argv)
{
    if (argc != 5) return 2;
    const int n = std::atoi(argv[1]);
    const int repeats = std::atoi(argv[2]);
    if (n < 1 || repeats < n) return 2;
    auto* ctx = codes_context_get_default();
    std::mutex mu;
    std::condition_variable cv;
    int generation = 0, done = 0;
    bool stop = false;
    const char* path = nullptr;
    std::vector<Result> results(n);
    std::vector<std::thread> workers;
    std::atomic<int> failures{0};
    report("initial", 0, {});
    for (int t = 0; t < n; ++t) {
        workers.emplace_back([&, t] {
            int seen = 0;
            for (;;) {
                std::unique_lock<std::mutex> lock(mu);
                cv.wait(lock, [&] { return stop || generation != seen; });
                if (stop) return;
                seen = generation;
                const char* input = path;
                lock.unlock();
                Result r;
                for (int repeat = t; repeat < repeats; repeat += n) {
                    FILE* f = std::fopen(input, "rb");
                    if (!f) { ++failures; break; }
                    int err = 0;
                    while (auto* h = codes_handle_new_from_file(ctx, f, PRODUCT_GRIB, &err)) {
                        long id = 0, version = 0;
                        char name[256] = {}, centre[80] = {};
                        size_t len = sizeof(name), clen = sizeof(centre);
                        int e1 = codes_get_long(h, "paramId", &id);
                        int e2 = codes_get_string(h, "shortName", name, &len);
                        int e3 = codes_get_long(h, "tablesVersion", &version);
                        int e4 = codes_get_string(h, "centre", centre, &clen);
                        if (e1 || e2 || e3 || e4) ++failures;
                        mix(r, std::to_string(id) + ":" + name + ":" + centre + ":" + std::to_string(version));
                        ++r.count;
                        codes_handle_delete(h);
                    }
                    if (err) ++failures;
                    std::fclose(f);
                }
                lock.lock();
                results[t] = r;
                ++done;
                cv.notify_all();
            }
        });
    }
    // The same workers and default context survive every phase.
    // First stabilize on one centre, then load all distinct table combinations.
    // The last 40 epochs are a constant working set, not continuously growing input.
    for (int epoch = 1; epoch <= 60; ++epoch) {
        std::unique_lock<std::mutex> lock(mu);
        path = epoch <= 8 ? argv[3] : argv[4];
        done = 0;
        ++generation;
        cv.notify_all();
        cv.wait(lock, [&] { return done == n; });
        report(epoch <= 8 ? "warm" : epoch <= 20 ? "expand" : "steady", epoch, results);
        if (failures) break;
    }
    {
        std::lock_guard<std::mutex> lock(mu);
        stop = true;
        cv.notify_all();
    }
    for (auto& worker : workers) worker.join();
    report("joined", 61, {});
    codes_context_delete(ctx);
    report("released", 62, {});
    return failures ? 1 : 0;
}
