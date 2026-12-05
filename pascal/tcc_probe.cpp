// Hardware smoke test for the Windows split backend; no model weights or production state.
#include <cuda.h>
#include <cuda_runtime_api.h>
#include <cstdio>
#include <cstdlib>

void rt(cudaError_t code, const char* what) {
    if (code != cudaSuccess) { std::fprintf(stderr, "%s: %s\n", what, cudaGetErrorString(code)); std::exit(1); }
}
void drv(CUresult code, const char* what) {
    if (code != CUDA_SUCCESS) { const char* text = nullptr; cuGetErrorName(code, &text); std::fprintf(stderr, "%s: %s\n", what, text ? text : "unknown"); std::exit(2); }
}
int main() {
    int count = 0;
    rt(cudaGetDeviceCount(&count), "get device count");
    if (count != 2) { std::fprintf(stderr, "Set CUDA_VISIBLE_DEVICES to exactly two GPUs\n"); return 3; }
    for (int i = 0; i < count; ++i) {
        rt(cudaSetDevice(i), "set device");
        cudaDeviceProp prop{};
        char bus[32]{};
        rt(cudaGetDeviceProperties(&prop, i), "get props");
        rt(cudaDeviceGetPCIBusId(bus, sizeof bus, i), "get PCI bus");
        if (prop.major != 6 || prop.minor != 0 || !prop.canMapHostMemory || !prop.tccDriver) return 4;
        unsigned* flag = nullptr;
        rt(cudaHostAlloc(reinterpret_cast<void**>(&flag), sizeof *flag, cudaHostAllocMapped | cudaHostAllocPortable), "allocate mapped host flag");
        *flag = 0;
        void* dev_flag = nullptr;
        rt(cudaHostGetDevicePointer(&dev_flag, flag, 0), "get mapped address");
        cudaStream_t stream = nullptr;
        rt(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking), "create stream");
        drv(cuStreamWriteValue32(stream, reinterpret_cast<CUdeviceptr>(dev_flag), 29, 0), "write flag");
        rt(cudaStreamSynchronize(stream), "verify host flag write");
        if (*flag != 29) return 5;
        drv(cuStreamWaitValue32(stream, reinterpret_cast<CUdeviceptr>(dev_flag), 29, CU_STREAM_WAIT_VALUE_GEQ), "wait for flag");
        rt(cudaStreamSynchronize(stream), "wait on stream flag");
        rt(cudaStreamDestroy(stream), "destroy stream");
        rt(cudaFreeHost(flag), "free host flag");
        std::printf("%s %s SM %d.%d: TCC + mapped host stream memops OK\n", bus, prop.name, prop.major, prop.minor);
    }
}
