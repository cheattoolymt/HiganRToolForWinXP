// Runs in the dedicated game directory with the same private assembly manifest.
// The distributed checker only tests API bindings. The separate build-time
// smoke test loads the pinned release DLL into its own disposable process.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>

static void print(const char *s) {
    DWORD bytes;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s, lstrlenA(s), &bytes, nullptr);
}

static bool check_api(const char *dll, const char *symbol) {
    HMODULE module = GetModuleHandleA(dll);
    if (!module) {
        static char system[MAX_PATH];
        UINT n = GetSystemDirectoryA(system, MAX_PATH);
        if (!n || n >= MAX_PATH - 1 - static_cast<UINT>(lstrlenA(dll))) return false;
        lstrcatA(system, "\\");
        lstrcatA(system, dll);
        module = LoadLibraryA(system);
    }
    if (module && GetProcAddress(module, symbol)) return true;
    print("Missing: ");
    print(dll);
    print(" / ");
    print(symbol);
    print("\r\n");
    return false;
}

extern "C" void WINAPI start() {
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
#ifdef TEST_OFFICIAL_DLL
    // No static WinHTTP imports here. Observe what the loader selected when
    // satisfying the dependencies of the original, dynamically loaded DLL.
    static WCHAR dll[MAX_PATH];
    DWORD n = GetFullPathNameW(L"..\\Official\\HiganRTool.dll", MAX_PATH, dll, nullptr);
    if (!n || n >= MAX_PATH || !LoadLibraryW(dll)) {
        print("Could not load the original DLL.\\r\\n");
        ExitProcess(5);
    }
#endif
    bool ok = true;
    // Check the binding before calling the offline API.
    static WCHAR actual[MAX_PATH], expected[MAX_PATH];
    HMODULE http = GetModuleHandleW(L"winhttp.dll");
    DWORD len = GetModuleFileNameW(http, actual, MAX_PATH);
    DWORD want = GetFullPathNameW(L"HiganRToolForWinXP.LanHttp\\winhttp.dll", MAX_PATH, expected, nullptr);
    if (!http || !len || len >= MAX_PATH || !want || want >= MAX_PATH || lstrcmpiW(actual, expected)) {
        print("Private LAN assembly inactive. Check the Game directory and manifests.\r\n");
        ExitProcess(2);
    }
#ifdef TEST_OFFICIAL_DLL
    print("Official v1.3.1 DLL loaded with the private LAN assembly.\r\n");
#else
    if (WinHttpOpen(nullptr, WINHTTP_ACCESS_TYPE_NO_PROXY, nullptr, nullptr, 0) ||
        GetLastError() != ERROR_NOT_SUPPORTED ||
        WinHttpWebSocketQueryCloseStatus(nullptr, nullptr, nullptr, 0, nullptr) != ERROR_NOT_SUPPORTED) {
        print("Unexpected HTTP provider.\r\n");
        ExitProcess(3);
    }
#endif
    // Generated from the two pinned official files at package time.
    #include "imports.inc"
    if (!ok) {
        print("OS compatibility APIs missing. See README-XP-LAN.txt.\r\n");
        ExitProcess(4);
    }
    print("Windows APIs and LAN assembly OK.\r\n");
    ExitProcess(0);
}
