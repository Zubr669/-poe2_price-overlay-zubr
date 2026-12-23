/* Windowed launcher: start overlay.pyw with pythonw and no console. */

#define WIN32_LEAN_AND_MEAN

#include <windows.h>
#include <stdio.h>

static void show_error(const wchar_t *message) {
    MessageBoxW(NULL, message, L"PoE2 price overlay", MB_OK | MB_ICONERROR);
}

static int path_exists(const wchar_t *path, int directory) {
    DWORD attr = GetFileAttributesW(path);
    if (attr == INVALID_FILE_ATTRIBUTES) {
        return 0;
    }
    if (directory) {
        return (attr & FILE_ATTRIBUTE_DIRECTORY) != 0;
    }
    return (attr & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

static int module_dir(wchar_t *out, DWORD cap) {
    DWORD n = GetModuleFileNameW(NULL, out, cap);
    DWORD i;
    if (n == 0 || n >= cap) {
        return 0;
    }
    for (i = n; i > 0; --i) {
        if (out[i - 1] == L'\\' || out[i - 1] == L'/') {
            out[i - 1] = 0;
            return 1;
        }
    }
    return 0;
}

static int launch(const wchar_t *exe, const wchar_t *command, const wchar_t *cwd) {
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    wchar_t mutable_command[32768];

    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));
    lstrcpynW(mutable_command, command, 32768);
    if (!CreateProcessW(exe, mutable_command, NULL, NULL, FALSE, 0, NULL, cwd, &si, &pi)) {
        return 0;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR cmd_line, int show) {
    wchar_t dir[MAX_PATH];
    wchar_t script[MAX_PATH];
    wchar_t found[MAX_PATH];
    wchar_t command[32768];

    (void)instance;
    (void)previous;
    (void)cmd_line;
    (void)show;

    if (!module_dir(dir, MAX_PATH)) {
        show_error(L"Could not find the overlay folder.");
        return 1;
    }

    _snwprintf(script, MAX_PATH, L"%s\\overlay.pyw", dir);
    script[MAX_PATH - 1] = 0;
    if (!path_exists(script, 0)) {
        show_error(L"overlay.pyw was not found next to this program.");
        return 1;
    }

    if (SearchPathW(NULL, L"pythonw.exe", NULL, MAX_PATH, found, NULL)) {
        _snwprintf(command, 32768, L"\"%s\" \"%s\"", found, script);
        command[32767] = 0;
        if (launch(found, command, dir)) {
            return 0;
        }
    }

    if (SearchPathW(NULL, L"pyw.exe", NULL, MAX_PATH, found, NULL)) {
        _snwprintf(command, 32768, L"\"%s\" -3 \"%s\"", found, script);
        command[32767] = 0;
        if (launch(found, command, dir)) {
            return 0;
        }
    }

    show_error(
        L"Python 3 was not found.\n"
        L"Install Python 3 from https://www.python.org/downloads/\n"
        L"Enable tcl/tk and IDLE, and Add python.exe to PATH.");
    return 1;
}
