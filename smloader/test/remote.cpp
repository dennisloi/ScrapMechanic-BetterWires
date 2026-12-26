// Test helper, another SMLoader mod: sets options from lines "<page> <option> <value>" in SMLoader/bwtest.txt.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "../smloader.h"
static const SMLoaderAPI* api; static int frame;
static void present(void*, void*) {
    if (++frame % 10) return; FILE* f = fopen("../SMLoader/bwtest.txt", "r"); if (!f) return; char page[64], id[64], v[64];
    while (fscanf(f, "%63s %63s %63s", page, id, v) == 3) {
        int ok = !strcmp(id, "open") ? api->MenuOpen(page) : *v == '#' ? api->MenuSetText(page, id, v) : api->MenuSetNumber(page, id, atof(v));
        api->Log("BWTEST %s %s = %s: %s", page, id, v, ok ? "ok" : "refused"); }
    fclose(f); remove("../SMLoader/bwtest.txt");
}
extern "C" __declspec(dllexport) void SMMod_Init(const SMLoaderAPI* a) { api = a; a->AddPresentCallback(present, nullptr); }
