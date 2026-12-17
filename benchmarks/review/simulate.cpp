// Paired random permutations for comparing review workload. Simulation only.
// The certification rule itself uses integer arithmetic in control.py.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <random>
#include <string>
#include <vector>

namespace {
enum Rule { Six, GapMixture, Gap, PprHalf, PprRare, Planned, OneLook, NumberOfRules };
constexpr std::array<const char*, NumberOfRules> names = {
    "six", "gap_mix", "gap", "ppr_half", "ppr_rare", "planned", "one_look"
};

struct Audit {
    int n, h;  // h = tolerance + 1
    std::vector<int> hits, cuts;
    std::vector<double> fact, half, rare, norm;

    Audit(int size, int first_bad, int errors)
        : n(size), h(first_bad), hits(n + 1), cuts(errors + 1),
          fact(n + 1), half(n + 1), rare(n + 1), norm(n + 1) {
        for (int i = 0; i <= n; i++) {
            fact[i] = std::lgamma(i + 1.);
            half[i] = std::lgamma(i + .5) - std::lgamma(.5);
            rare[i] = std::lgamma(i + 49.5) - std::lgamma(49.5);
            norm[i] = std::lgamma(i + 50.) - std::lgamma(50.);
        }
    }

    template<Rule rule>
    bool passes(int t) const {
        const int k0 = hits[t] + h; // least total still inconsistent with release
        if (t + h > n) return true;
        if constexpr (rule == PprHalf || rule == PprRare) {
            // Prior-posterior ratio. Exclude only on the upper side of the
            // likelihood, where increasing the tested count cannot restore it.
            for (int i = 1; i <= t; i++) {
                const int k = hits[i];
                if (1LL * i * k0 < 1LL * n * k) continue;
                const double log_null = fact[k0] - fact[k0-k] + fact[n-k0]
                    - fact[n-k0-i+k] - fact[n] + fact[n-i];
                const double log_alt = rule == PprHalf
                    ? half[k] + half[i-k] - fact[i]
                    : half[k] + rare[i-k] - norm[i];
                if (log_alt - log_null >= std::log(20.) - 1e-10) return true;
            }
        } else {
            constexpr std::array<double,6> stake = {1.,.75,.5,.25,.125,.0625};
            std::array<double,6> wealth = {1,1,1,1,1,1};
            std::array<double,6> gap{};
            for (int j = 0; j < 6; j++) {
                gap[j] = rule == Gap ? h : std::ceil(stake[j] * h);
            }
            int e = k0;
            for (int i = 0; i < t; i++) {
                const int r = n - i;
                const bool hit = hits[i+1] > hits[i];
                double sum = 0;
                for (int j = 0; j < 6; j++) {
                    // e >= h throughout a test of the first unacceptable count.
                    double a = rule == Six ? stake[j] * e : gap[j];
                    wealth[j] *= hit ? (e-a) / e : 1. + a / (r-e);
                    sum += wealth[j];
                }
                if (sum >= 120. - 1e-9) return true;
                e -= hit;
            }
        }
        return false;
    }

    template<Rule rule>
    int stop() const {
        // Running intersection makes release monotone in time.
        int lo = 0, hi = n - h + 1;
        while (hi - lo > 1) {
            int mid = (lo + hi) / 2;
            if (passes<rule>(mid)) hi = mid;
            else lo = mid;
        }
        return hi;
    }

    int plan() const {
        for (int j = 0; j < int(cuts.size()); j++) {
            if (hits[cuts[j]] <= j) return cuts[j];
        }
        return n - h + 1;
    }
};

void shuffle(std::vector<int> &items, std::mt19937 &gen) {
    // Fixed Fisher-Yates implementation. Rejection avoids modulo bias.
    for (std::uint32_t i = items.size(); i > 1; i--) {
        std::uint32_t value;
        do { value = gen(); } while (value < std::uint32_t(-i) % i);
        std::swap(items[i-1], items[value % i]);
    }
}
}  // namespace

int main() {
    std::cout << "scenario,n,k,B,repeats,rule,mean,p10,p50,p90,false_stops\n"
              << std::setprecision(12);
    std::string scenario;
    int n, k, h, repeats;
    while (std::cin >> scenario >> n >> k >> h >> repeats) {
        if (n < 1 || k < 0 || k > n || h < 1 || h > n || repeats <= 0) return 2;
        Audit audit(n, h, k);
        for (int &cut : audit.cuts) {
            if (!(std::cin >> cut) || cut < 0 || cut > n - h + 1) return 2;
        }
        std::mt19937 gen(8881 + n * 131 + 39 * k);
        std::vector<int> labels(n);
        std::fill_n(labels.begin(), k, 1);
        std::array<std::vector<int>, NumberOfRules> values;
        std::array<int, NumberOfRules> unsafe{};
        for (int trial = 0; trial < repeats; trial++) {
            shuffle(labels, gen);
            std::partial_sum(labels.begin(), labels.end(), audit.hits.begin()+1);
            const std::array<int, NumberOfRules> stops = {
                audit.stop<Six>(), audit.stop<GapMixture>(), audit.stop<Gap>(),
                audit.stop<PprHalf>(), audit.stop<PprRare>(), audit.plan(),
                audit.hits[audit.cuts[0]] ? n - h + 1 : audit.cuts[0]
            };
            for (int j = 0; j < NumberOfRules; j++) {
                values[j].push_back(stops[j]);
                unsafe[j] += k - audit.hits[stops[j]] >= h;
            }
        }
        for (int j = 0; j < NumberOfRules; j++) {
            auto &v = values[j];
            std::sort(v.begin(), v.end());
            std::cout << scenario << "," << n << "," << k << "," << h-1 << ","
                      << repeats << "," << names[j] << ","
                      << std::accumulate(v.begin(), v.end(), 0.) / repeats << ","
                      << v[repeats/10] << "," << v[repeats/2] << "," << v[9*repeats/10]
                      << "," << unsafe[j] << "\n";
        }
        std::cout.flush();
    }
    return 0;
}
