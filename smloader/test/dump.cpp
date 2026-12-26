// Writes every texture for the settings on stdin as raw RGBA. For compare.py.
#include <cstdio>
#include <iostream>
#include <chrono>
#include "../textures.h"
int main(int, char** v) {
    Settings s; std::string k; double d; double* n[] = {&s.bearing_size, &s.bearing_depth, &s.bearing_bar, &s.dot_percent, &s.icon_size, &s.dot_bar, &s.wire_bar, &s.number_size, &s.number_bar};
    for (auto p : n) std::cin >> *p;
    std::cin >> s.number_font >> s.wire_style >> s.colourblind >> s.unconnected >> s.number_colours >> s.number_colour >> s.outline_colour; for (auto& e : s.each) std::cin >> e;
    auto t = std::chrono::steady_clock::now(); std::string path;
    while (std::cin >> path) { Image i = make_texture("$GAME_DATA/" + path, s); size_t a = path.rfind('/'); FILE* f = fopen((std::string(v[1]) + "/" + path.substr(a + 1) + ".raw").c_str(), "wb"); int h[2] = {i.w, i.h}; fwrite(h, 4, 2, f); fwrite(i.p.data(), 1, i.p.size(), f); fclose(f); }
    printf("%.0f", std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t).count());
}
