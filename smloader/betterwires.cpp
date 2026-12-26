// Better Wires as an SMLoader mod: the textures of the Connect Tool are made here, from the settings on the MODS page,
// and put in place of the game's while it runs. No game file is changed.
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <condition_variable>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <thread>
#include "smloader.h"
#include "textures.h"

static const char* const PAGE = "betterwires";
static const DWORD GAME_BUILD = 0x6b24086b;      // PE timestamp of Scrap Mechanic 1.1.0.917
static const size_t RESOURCES = 0x1a9dc90;       // pointer to the game's resource manager
static const size_t MARKER_CALL = 0x2c84ea, MARKER_MATRIX = 0x6260e0; // draw joints: position, rotation, scale -> matrix
static const double MESH_MIDDLE = -0.49342;      // the centre of the marker's mesh, along z

static const SMLoaderAPI* api;
static uint8_t* game;
template <class T> static T& at(void* p, size_t offset) { return *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + offset); }

// ---- settings
struct Slider { const char *id, *label, *info; double Settings::*value; };
static const Slider SLIDERS[] = { // same order as RANGES
    {"bearing_size", "Size", nullptr, &Settings::bearing_size},
    {"bearing_depth", "Thickness", nullptr, &Settings::bearing_depth},
    {"bearing_bar", "Black ring", nullptr, &Settings::bearing_bar},
    {"dot_percent", "Dot size", "100% is the size in the original game", &Settings::dot_percent},
    {"icon_size", "Icon size", "Seats, ammo, water, batteries, chemicals and gas", &Settings::icon_size},
    {"dot_bar", "Black ring", nullptr, &Settings::dot_bar},
    {"wire_bar", "Black edges", nullptr, &Settings::wire_bar},
    {"number_size", "Size", nullptr, &Settings::number_size},
    {"number_bar", "Outline", nullptr, &Settings::number_bar},
};
static std::mutex lock;             // guards the variables up to `ready`
static std::condition_variable wake;
static Settings settings;
static int wanted = 1;              // counts changes of the settings
static const int NONE = -1, CUSTOM = -2;
static int preset = NONE;           // chosen on the page and still to be applied; CUSTOM: another setting was changed
struct Look { int version = 0; std::map<std::string, std::vector<Image>> textures; }; // each with its smaller copies
static std::shared_ptr<Look> ready;
static bool applying = false;       // game thread only
static float markerSize = 1, markerDepth = 1;

static uint32_t colour(const char* id, uint32_t fallback) {
    char t[32]; return api->MenuGetText(PAGE, id, t, sizeof t) == 7 && t[0] == '#' ? uint32_t(strtoul(t + 1, nullptr, 16)) : fallback;
}
static std::string colour(uint32_t rgb) { char t[8]; snprintf(t, sizeof t, "#%06X", rgb); return t; }
static std::string each(int i) { return "number_" + std::to_string(i + 1) + "_colour"; }

static void read_settings() {
    Settings s = PRESETS[0].s; auto number = [](const char* id, double d) { return api->MenuGetNumber(PAGE, id, d); };
    for (auto& i : SLIDERS) s.*i.value = number(i.id, s.*i.value);
    s.number_font = int(number("number_font", 0)); s.wire_style = int(number("wire_style", 0));
    s.colourblind = number("colourblind", 0) != 0; s.unconnected = number("unconnected", 0) != 0; s.number_colours = number("number_colours", 0) != 0;
    s.number_colour = colour("number_colour", s.number_colour); s.outline_colour = colour("outline_colour", s.outline_colour);
    for (int i = 0; i < 10; i++) s.each[i] = colour(each(i).c_str(), s.each[i]);
    std::lock_guard<std::mutex> l(lock);
    settings = s; markerSize = float(s.bearing_size / 100); markerDepth = float(s.bearing_depth / 100); wanted++; wake.notify_one();
}
static void changed(const SMMenuEvent* e, void*) {
    if (e->kind != SMMENU_CHANGED || applying) return;
    if (!strcmp(e->option, "preset")) { std::lock_guard<std::mutex> l(lock); preset = int(e->number); return; }
    { std::lock_guard<std::mutex> l(lock); preset = CUSTOM; }
    read_settings();
}
static void apply_preset() { // from the present callback, not from inside the menu's own event
    int n; { std::lock_guard<std::mutex> l(lock); n = preset; preset = NONE; }
    if (n == CUSTOM) { applying = true; api->MenuSetNumber(PAGE, "preset", 0); applying = false; }
    if (n < 1 || n > int(std::size(PRESETS))) return; // 0 is "Custom"
    const Settings& s = PRESETS[n - 1].s; applying = true;
    for (auto& i : SLIDERS) api->MenuSetNumber(PAGE, i.id, s.*i.value);
    api->MenuSetNumber(PAGE, "number_font", s.number_font); api->MenuSetNumber(PAGE, "wire_style", s.wire_style);
    api->MenuSetNumber(PAGE, "colourblind", s.colourblind); api->MenuSetNumber(PAGE, "unconnected", s.unconnected); api->MenuSetNumber(PAGE, "number_colours", s.number_colours);
    api->MenuSetText(PAGE, "number_colour", colour(s.number_colour).c_str()); api->MenuSetText(PAGE, "outline_colour", colour(s.outline_colour).c_str());
    for (int i = 0; i < 10; i++) api->MenuSetText(PAGE, each(i).c_str(), colour(s.each[i]).c_str());
    applying = false; read_settings();
}

static void add(int type, const char* id, const char* label, const char* info = nullptr, double number = 0, const char* const* choices = nullptr,
                const char* text = nullptr, const char* enabledBy = nullptr, const int* range = nullptr) {
    SMMenuOption o{}; o.size = sizeof o; o.type = type; o.id = id; o.label = label; o.description = info; o.defNumber = number; o.choices = choices; o.defText = text; o.enabledBy = enabledBy; o.fn = changed;
    if (range) { o.min = range[0]; o.max = range[1]; o.step = 1; o.format = "%.0f%%"; }
    if (!api->MenuAddOption(PAGE, &o)) api->Log("Better Wires: the option \"%s\" was refused", label);
}
static void make_page() {
    SMMenuPage p{}; p.size = sizeof p; p.id = PAGE; p.name = "Better Wires"; p.version = "1.2.0"; p.description = "The look of the Connect Tool. Changes show up right away."; api->MenuAddPage(&p);
    const Settings d = PRESETS[0].s; int k = 0;
    auto slider = [&] { auto& i = SLIDERS[k]; add(SMMENU_SLIDER, i.id, i.label, i.info, d.*i.value, nullptr, nullptr, nullptr, RANGES[k]); k++; };
    static std::vector<const char*> presets{"Custom"}; for (auto& i : PRESETS) presets.push_back(i.name); presets.push_back(nullptr);
    add(SMMENU_CHOICE, "preset", "Preset", "Replaces all settings below", 0, presets.data());
    add(SMMENU_SECTION, nullptr, "BEARINGS"); slider(); slider(); slider();
    add(SMMENU_TOGGLE, "colourblind", "Colourblind colours", "Blue and orange instead of green and red");
    add(SMMENU_TOGGLE, "unconnected", "Ring on unconnected bearings");
    add(SMMENU_SECTION, nullptr, "DOTS AND ICONS"); slider(); slider(); slider();
    add(SMMENU_SECTION, nullptr, "WIRES"); add(SMMENU_CHOICE, "wire_style", "Arrows", nullptr, 0, WIRE_STYLES); slider();
    add(SMMENU_SECTION, nullptr, "NUMBERS"); add(SMMENU_CHOICE, "number_font", "Font", nullptr, 0, NUMBER_FONTS); slider(); slider();
    add(SMMENU_COLOR, "outline_colour", "Outline colour", nullptr, 0, nullptr, colour(d.outline_colour).c_str());
    add(SMMENU_COLOR, "number_colour", "Colour", nullptr, 0, nullptr, colour(d.number_colour).c_str(), "!number_colours");
    add(SMMENU_TOGGLE, "number_colours", "A colour for each number");
    for (int i = 0; i < 10; i++) add(SMMENU_COLOR, each(i).c_str(), ("Number " + std::to_string(i + 1)).c_str(), nullptr, 0, nullptr, colour(d.each[i]).c_str(), "number_colours");
}

// ---- drawing the textures takes up to a tenth of a second, so it has its own thread
static std::vector<std::string> names() {
    std::vector<std::string> n{"$GAME_DATA/Textures/transparent.tga"};
    for (auto i : {"cw.tga", "ccw.tga", "controlled.tga", "controlled_ccw.tga", "connection.tga", "motorpoint.png", "t_cp_driverseat.png", "t_cp_ammo.png", "t_cp_water.png",
                   "t_cp_battery.png", "t_cp_chemical.png", "t_cp_gas.png"}) n.push_back(TEX + i);
    for (int i = 1; i <= 10; i++) n.push_back(TEX + (i < 10 ? "j_0" : "j_") + std::to_string(i) + ".png");
    return n;
}
static void painter() {
    int done = 0;
    for (;;) {
        Settings s; auto look = std::make_shared<Look>();
        { std::unique_lock<std::mutex> l(lock); wake.wait(l, [&] { return wanted != done; }); done = look->version = wanted; s = settings; }
        for (auto& n : names()) {
            Image i = make_texture(n, s); if (!i.w) i = Image(128, 128); // no ring on unconnected bearings
            for (int y = 0; y < i.h / 2; y++) std::swap_ranges(i.at(0, y), i.at(0, y) + i.w * 4, i.at(0, i.h - 1 - y)); // the game stores the bottom row first
            auto& levels = look->textures[n]; levels.push_back(std::move(i)); while (levels.back().w > 1 || levels.back().h > 1) levels.push_back(half(levels.back()));
        }
        std::lock_guard<std::mutex> l(lock); ready = look;
    }
}

// ---- replacing the game's textures
struct GameString { union { char text[16]; const char* p; }; size_t size, room; std::string str() const { return std::string(room > 15 ? p : text, size); } };
typedef int (*MutexFn)(void*);
static MutexFn try_lock, unlock;
struct Ours { ID3D11ShaderResourceView* view; int version; };
static std::map<void*, Ours> ours;  // by the game's texture resource

static bool replace(ID3D11Device* device, void* texture, const std::vector<std::string>& paths, const Look& look) {
    auto& tex = at<ID3D11Texture2D*>(texture, 0x20); auto& view = at<ID3D11ShaderResourceView*>(texture, 0x30); if (!tex || !view) return false;
    D3D11_TEXTURE2D_DESC d; tex->GetDesc(&d); D3D11_SHADER_RESOURCE_VIEW_DESC v; view->GetDesc(&v);
    if (d.Format != DXGI_FORMAT_R8G8B8A8_UNORM || d.ArraySize != paths.size()) return false;
    std::vector<D3D11_SUBRESOURCE_DATA> data;
    for (auto& p : paths) {
        auto& levels = look.textures.at(p); size_t first = 0; // an image can be larger than the game's texture, if the game's quality is reduced
        while (first < levels.size() && UINT(levels[first].w) > d.Width) first++;
        if (first + d.MipLevels > levels.size() || UINT(levels[first].w) != d.Width || UINT(levels[first].h) != d.Height) return false;
        for (UINT m = 0; m < d.MipLevels; m++) data.push_back({levels[first + m].p.data(), UINT(levels[first + m].w) * 4, 0});
    }
    d.Usage = D3D11_USAGE_IMMUTABLE; d.CPUAccessFlags = 0; d.BindFlags = D3D11_BIND_SHADER_RESOURCE; d.MiscFlags = 0;
    ID3D11Texture2D* newTex = nullptr; ID3D11ShaderResourceView* newView = nullptr;
    if (FAILED(device->CreateTexture2D(&d, data.data(), &newTex))) return false;
    if (FAILED(device->CreateShaderResourceView(newTex, &v, &newView))) { newTex->Release(); return false; }
    std::swap(tex, newTex); std::swap(view, newView); newView->Release(); newTex->Release(); // the game releases ours when it unloads the texture
    return true;
}
static void present(void* swapChain, void*) {
    static int frame, reported; static std::shared_ptr<Look> look;
    apply_preset();
    { std::lock_guard<std::mutex> l(lock); if (ready != look) { look = ready; frame = 0; } }
    if (!look || frame++ % 15) return; // the game loads its textures again for each world
    void* manager = at<void*>(game, RESOURCES); if (!manager) return;
    if (try_lock(static_cast<uint8_t*>(manager) + 0x40)) { frame = 0; return; }
    struct Found { void *resource, *texture; std::vector<std::string> paths; }; std::vector<Found> found;
    for (auto r = at<void**>(manager, 0x518), end = at<void**>(manager, 0x520); r < end; r++) {
        if (!*r || at<int>(*r, 0x18) != 3 || !at<void*>(*r, 8)) continue; // 3 = loaded
        auto first = at<GameString*>(*r, 0x48), last = at<GameString*>(*r, 0x50); if (first == last) continue;
        std::vector<std::string> paths; bool tool = false; // transparent.tga alone is used for other things too
        for (auto s = first; s < last; s++) { std::string p = s->str(); if (!look->textures.count(p)) { tool = false; break; } tool |= p.compare(0, TEX.size(), TEX) == 0; paths.push_back(p); }
        if (tool && paths.size() == size_t(last - first)) found.push_back({*r, at<void*>(*r, 8), paths});
    }
    ID3D11Device* device = nullptr; int count = 0; std::map<void*, Ours> now;
    for (auto& f : found) {
        auto o = ours.find(f.resource); auto view = at<ID3D11ShaderResourceView*>(f.texture, 0x30);
        if (o != ours.end() && o->second.view == view && o->second.version == look->version) { now.insert(*o); continue; }
        if (!device && FAILED(static_cast<IDXGISwapChain*>(swapChain)->GetDevice(__uuidof(ID3D11Device), reinterpret_cast<void**>(&device)))) break;
        if (replace(device, f.texture, f.paths, *look)) count++; else if (reported++ < 8) api->Log("Better Wires: could not replace %s", f.paths.back().c_str());
        now[f.resource] = {at<ID3D11ShaderResourceView*>(f.texture, 0x30), look->version};
    }
    ours.swap(now); if (device) device->Release();
    unlock(static_cast<uint8_t*>(manager) + 0x40);
    if (count) api->Log("Better Wires: %d textures replaced (look %d)", count, look->version);
}

// ---- the size of the bearing markers
typedef float* (*MatrixFn)(void*, float*);
static float* marker_matrix(void* transform, float* out) {
    float* m = reinterpret_cast<MatrixFn>(game + MARKER_MATRIX)(transform, out); float size = markerSize, depth = size * markerDepth;
    for (int i = 0; i < 3; i++) { m[12 + i] += m[8 + i] * float(MESH_MIDDLE) * (1 - depth); m[i] *= size; m[4 + i] *= size; m[8 + i] *= depth; }
    return m;
}
static bool hook_marker() {
    uint8_t* call = game + MARKER_CALL; int32_t old; memcpy(&old, call + 1, 4);
    if (*call != 0xe8 || call + 5 + old != game + MARKER_MATRIX) return false;
    uint8_t* near_ = nullptr; // a jump within 2 GB of the game
    for (size_t d = 0x10000; !near_ && d < 0x70000000; d += 0x10000) near_ = static_cast<uint8_t*>(VirtualAlloc(game - d, 0x1000, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!near_) return false;
    const uint8_t jump[] = {0xff, 0x25, 0, 0, 0, 0}; void* to = reinterpret_cast<void*>(&marker_matrix); memcpy(near_, jump, 6); memcpy(near_ + 6, &to, 8);
    DWORD p; VirtualProtect(near_, 0x1000, PAGE_EXECUTE_READ, &p); int32_t rel = int32_t(near_ - (call + 5));
    if (!VirtualProtect(call, 5, PAGE_EXECUTE_READWRITE, &p)) return false;
    memcpy(call + 1, &rel, 4); VirtualProtect(call, 5, p, &p); FlushInstructionCache(GetCurrentProcess(), call, 5);
    return true;
}

extern "C" __declspec(dllexport) void SMMod_Init(const SMLoaderAPI* a) {
    api = a; game = reinterpret_cast<uint8_t*>(GetModuleHandleA(nullptr));
    if (api->version < 5) { api->Log("Better Wires needs SMLoader 1.6 or newer"); return; }
    auto nt = reinterpret_cast<IMAGE_NT_HEADERS*>(game + reinterpret_cast<IMAGE_DOS_HEADER*>(game)->e_lfanew);
    HMODULE crt = GetModuleHandleA("MSVCP140.dll");
    try_lock = reinterpret_cast<MutexFn>(GetProcAddress(crt, "_Mtx_trylock")); unlock = reinterpret_cast<MutexFn>(GetProcAddress(crt, "_Mtx_unlock"));
    if (nt->FileHeader.TimeDateStamp != GAME_BUILD || !try_lock || !unlock) { api->Log("Better Wires: this version of the game is not supported yet, nothing is changed"); return; }
    make_page(); read_settings();
    // The marker's mesh has black bars on its side. This is the only file the game has to read from the mod.
    if (!api->ContentAdd("$GAME_DATA/Mesh/bearing_connect.mesh", reinterpret_cast<const char*>(MESH), sizeof MESH)) api->Log("Better Wires: the bearing mesh was refused");
    if (!hook_marker()) api->Log("Better Wires: the bearing size cannot be changed");
    std::thread(painter).detach();
    api->AddPresentCallback(present, nullptr);
    api->Log("Better Wires is on");
}
