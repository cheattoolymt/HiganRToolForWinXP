// Runs in the dedicated game directory with the same private assembly manifest.
// Only checks the OS bindings. Does not load the game or the netplay DLL.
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
    if (WinHttpOpen(nullptr, WINHTTP_ACCESS_TYPE_NO_PROXY, nullptr, nullptr, 0) ||
        GetLastError() != ERROR_NOT_SUPPORTED ||
        WinHttpWebSocketQueryCloseStatus(nullptr, nullptr, nullptr, 0, nullptr) != ERROR_NOT_SUPPORTED) {
        print("Unexpected HTTP provider.\r\n");
        ExitProcess(3);
    }
    // Generated from the two pinned official files at package time.
    #include "imports.inc"
    if (!ok) {
        print("OS compatibility APIs missing. See README-XP-LAN.txt.\r\n");
        ExitProcess(4);
    }
    print("Windows APIs and LAN assembly OK.\r\n");
    ExitProcess(0);
}
