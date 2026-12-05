// Compare the CPU fallback's FP16 fused multiply-add with an independent test oracle.
#include "cpu_experts.hpp"
#include <cstdio>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
int main() {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    uint16_t args[3];
    while (std::fread(args, sizeof *args, 3, stdin) == 3) {
        const uint16_t out = fnx::cpux::f16_fma_ref(args[0], args[1], args[2]);
        if (std::fwrite(&out, sizeof out, 1, stdout) != 1) return 1;
    }
    return std::ferror(stdin) ? 2 : 0;
}
