// The textures of Better Wires, made from the settings. A port of the drawing code in src/customizer.py:
// change both together, test/compare.py checks that they match.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

static const double PI = 3.14159265358979;

struct Settings {
    double bearing_size = 100, bearing_depth = 100, bearing_bar = 100, dot_percent = 67, icon_size = 100, dot_bar = 100,
           wire_bar = 100, number_size = 100, number_bar = 100;
    int number_font = 0, wire_style = 0;
    bool colourblind = false, unconnected = false, number_colours = false;
    uint32_t number_colour = 0xffffff, outline_colour = 0, each[10] = {};
};
// Same order as in customizer.py.
static const char* const WIRE_STYLES[] = {"Default", "Alternative", "Triangle", "Many triangles", "Chevron", "Double chevron",
                                          "Many chevrons", "Long arrow", "Fishbone", "None", nullptr};
static const char* const NUMBER_FONTS[] = {"Default", "Classic", "Condensed", "Wide", "Serif", "Soft", "Pixel", nullptr};

#include "assets.h" // made by gen_assets.py; needs Settings

struct Mask { // one byte per pixel
    int w = 0, h = 0; std::vector<uint8_t> p;
    Mask() = default; Mask(int w, int h) : w(w), h(h), p(size_t(w) * h) {}
    uint8_t& at(int x, int y) { return p[size_t(y) * w + x]; }
    uint8_t at(int x, int y) const { return p[size_t(y) * w + x]; }
};
struct Image { // RGBA, not premultiplied
    int w = 0, h = 0; std::vector<uint8_t> p;
    Image() = default; Image(int w, int h) : w(w), h(h), p(size_t(w) * h * 4) {}
    uint8_t* at(int x, int y) { return &p[(size_t(y) * w + x) * 4]; }
    const uint8_t* at(int x, int y) const { return &p[(size_t(y) * w + x) * 4]; }
    Mask alpha() const { Mask m(w, h); for (size_t i = 0; i < m.p.size(); i++) m.p[i] = p[i * 4 + 3]; return m; }
    void alpha(const Mask& m) { for (size_t i = 0; i < m.p.size(); i++) p[i * 4 + 3] = m.p[i]; }
};
static uint8_t to_byte(double v) { return uint8_t(std::clamp(std::lround(v), 0l, 255l)); }

// ---- pictures stored in assets.h: run-length coded, one colour plane after the other
static std::vector<uint8_t> unpack(const Asset& a) {
    std::vector<uint8_t> out; out.reserve(size_t(a.w) * a.h * a.planes);
    for (const uint8_t *s = a.data, *e = s + a.size; s < e;) {
        int n = *s++;
        if (n < 128) { out.insert(out.end(), s, s + n + 1); s += n + 1; }
        else { out.insert(out.end(), size_t(n) - 126, *s++); }
    }
    out.resize(size_t(a.w) * a.h * a.planes);
    return out;
}
static const Asset* asset(const std::string& name) {
    for (auto& a : ASSETS) if (name == a.name) return &a;
    return nullptr;
}
static Image picture(const std::string& name) {
    auto a = asset(name); Image i(a->w, a->h); auto d = unpack(*a); size_t n = size_t(a->w) * a->h;
    for (size_t k = 0; k < n; k++) for (int c = 0; c < 4; c++) i.p[k * 4 + c] = d[n * c + k];
    return i;
}
static Mask shape(const std::string& name) { auto a = asset(name); Mask m(a->w, a->h); m.p = unpack(*a); return m; }

// ---- drawing
static Mask disc(int size, double radius) {
    Mask m(size, size); if (radius <= 0) return m;
    double c = size / 2.0;
    for (int y = 0; y < size; y++) for (int x = 0; x < size; x++) {
        int in = 0;
        for (int s = 0; s < 16; s++) { double dx = x + (s % 4 + .5) / 4 - c, dy = y + (s / 4 + .5) / 4 - c; in += dx * dx + dy * dy <= radius * radius; }
        m.at(x, y) = to_byte(in * 255 / 16.0);
    }
    return m;
}
static Mask grow(const Mask& m, double radius) { // thicken by a number of pixels, with soft edges
    if (radius <= 0) return m;
    Mask out = m; int reach = int(radius + 1.5);
    for (int dy = -reach; dy <= reach; dy++) for (int dx = -reach; dx <= reach; dx++) {
        double weight = std::min(1.0, radius + .5 - std::hypot(dx, dy)); if (weight <= 0) continue;
        uint8_t t[256]; for (int v = 0; v < 256; v++) t[v] = uint8_t(v * weight);
        for (int y = std::max(0, dy); y < m.h + std::min(0, dy); y++) {
            int x0 = std::max(0, dx), x1 = m.w + std::min(0, dx); if (x1 <= x0) continue;
            const uint8_t* s = &m.p[size_t(y - dy) * m.w + x0 - dx]; uint8_t* o = &out.p[size_t(y) * m.w + x0];
            for (int n = x1 - x0; n--; s++, o++) if (t[*s] > *o) *o = t[*s];
        }
    }
    return out;
}
static Mask subtract(const Mask& a, const Mask& b) { Mask m = a; for (size_t i = 0; i < m.p.size(); i++) m.p[i] = uint8_t(std::max(0, a.p[i] - b.p[i])); return m; }
static Image solid(uint32_t rgb, const Mask& m) { // hidden pixels stay black, or a light fringe appears in the distance
    Image i(m.w, m.h);
    for (size_t k = 0; k < m.p.size(); k++) if (m.p[k]) { i.p[k * 4] = uint8_t(rgb >> 16); i.p[k * 4 + 1] = uint8_t(rgb >> 8); i.p[k * 4 + 2] = uint8_t(rgb); i.p[k * 4 + 3] = m.p[k]; }
    return i;
}
static Image over(const Image& below, const Image& top) {
    Image o = below;
    for (size_t k = 0; k < o.p.size(); k += 4) {
        double a = top.p[k + 3] / 255.0, b = below.p[k + 3] / 255.0 * (1 - a), s = a + b; if (a == 0) continue;
        for (int c = 0; c < 3; c++) o.p[k + c] = to_byte((top.p[k + c] * a + below.p[k + c] * b) / s);
        o.p[k + 3] = to_byte(s * 255);
    }
    return o;
}
// Lanczos resampling of `planes` interleaved floats, from the box (x0, y0, side, side) to size x size
static std::vector<float> resample(const std::vector<float>& in, int w, int h, int planes, double x0, double y0, double bw, double bh, int ow, int oh) {
    auto pass = [planes](const std::vector<float>& s, int n, int lines, double from, double len, int out, bool rows) {
        std::vector<float> d(size_t(out) * lines * planes); double scale = len / out, f = std::max(1.0, scale), reach = 3 * f;
        for (int o = 0; o < out; o++) {
            double c = from + (o + .5) * scale; int a = std::max(0, int(c - reach + .5)), b = std::min(n, int(c + reach + .5)); std::vector<double> k; double sum = 0;
            for (int i = a; i < b; i++) { double x = (i + .5 - c) / f, v = x == 0 ? 1 : std::fabs(x) >= 3 ? 0 : 3 * std::sin(PI * x) * std::sin(PI * x / 3) / (PI * PI * x * x); k.push_back(v); sum += v; }
            for (int l = 0; l < lines; l++) for (int p = 0; p < planes; p++) {
                double v = 0; for (int i = a; i < b; i++) v += k[i - a] * (rows ? s[(size_t(l) * n + i) * planes + p] : s[(size_t(i) * lines + l) * planes + p]);
                (rows ? d[(size_t(l) * out + o) * planes + p] : d[(size_t(o) * lines + l) * planes + p]) = float(std::clamp(sum ? v / sum : 0, 0.0, 255.0));
            }
        }
        return d;
    };
    return pass(pass(in, w, h, x0, bw, ow, true), h, ow, y0, bh, oh, false);
}
static Image scale_about_centre(const Image& s, double factor) {
    if (factor == 1) return s;
    int side = std::max(1, int(std::lround(s.w * factor))), at = int(std::floor((s.w - side) / 2.0)); std::vector<float> f(s.p.size());
    for (size_t k = 0; k < f.size(); k += 4) { float a = s.p[k + 3] / 255.f; for (int c = 0; c < 3; c++) f[k + c] = s.p[k + c] * a; f[k + 3] = s.p[k + 3]; }
    f = resample(f, s.w, s.h, 4, 0, 0, s.w, s.h, side, side); Image o(s.w, s.h);
    for (int y = 0; y < side; y++) for (int x = 0; x < side; x++) {
        if (x + at < 0 || y + at < 0 || x + at >= s.w || y + at >= s.h) continue;
        const float* q = &f[(size_t(y) * side + x) * 4]; uint8_t* d = o.at(x + at, y + at); if (q[3] < .5f) continue;
        for (int c = 0; c < 3; c++) d[c] = to_byte(q[c] * 255 / q[3]); d[3] = to_byte(q[3]);
    }
    return o;
}

// ---- the textures
static Image bearing_texture(const std::string& name, double bar, double depth, bool colourblind) {
    if (bar == 1 && depth == 1) return picture((colourblind && name.compare(0, 10, "controlled") == 0 ? "blind_" : "mod_") + name);
    const int size = 128; double inner = 61 - 7.3 * bar; Image out(size, size); // the mesh shows the texture up to a radius of 61
    if (name != "transparent") {
        Image art = picture(name); uint32_t outline = 0; double width = 1.5;
        if (name == "cw" || name == "ccw") { // the game's arrows are half transparent
            Mask a = art.alpha(); int count[256] = {}, body = 64; for (auto v : a.p) count[v]++;
            for (int v = 64; v < 256; v++) if (count[v] > count[body]) body = v;
            for (auto& v : a.p) v = uint8_t(std::min(255, v * 255 / body));
            art = solid(0, a); outline = 0xebebeb; width = 2.5;
        } else if (colourblind) for (size_t k = 0; k < art.p.size(); k += 4) {
            uint32_t c = art.p[k] > art.p[k + 1] ? 0xff9e00 : 0x006bd9; art.p[k] = uint8_t(c >> 16); art.p[k + 1] = uint8_t(c >> 8); art.p[k + 2] = uint8_t(c);
        }
        art = scale_about_centre(art, std::min(1.0, inner / 54)); // make room for a thick ring
        out = over(solid(outline, grow(art.alpha(), width)), art);
    }
    if (bar > 0) {
        out = over(out, solid(0, subtract(disc(size, 63.5), disc(size, inner))));
        // The side of the marker is drawn from the 20x16 pixels in the corner: the ends become the two black bars.
        double width = std::min(10.0, 4 * bar / depth);
        for (int x = 0; x < 20; x++) for (int y = 0; y < 16; y++) { uint8_t* q = out.at(x, y); q[0] = q[1] = q[2] = 0; q[3] = to_byte(255 * std::clamp(width - std::min(x, 19 - x), 0.0, 1.0)); }
    }
    return out;
}
static Image dot_texture(double size, double bar) {
    if (size == .67 && bar == 1) return picture("mod_motorpoint");
    double outer = 118 * size; if (bar == 0) return solid(0xffffff, disc(256, outer)); // 118: the game's own dot
    return over(solid(0, disc(256, outer)), solid(0xffffff, disc(256, outer - 6.6 * bar)));
}
static Image icon_texture(const std::string& name, double size, double bar) {
    if (size == 1 && bar == 1) return picture("mod_" + name);
    double outer = 120 * size; Image art = scale_about_centre(picture(name), outer / 119); Mask a = art.alpha(), clip = disc(256, outer - .5);
    for (size_t i = 0; i < a.p.size(); i++) a.p[i] = to_byte(a.p[i] * clip.p[i] / 255.0);
    art.alpha(a);
    return bar > 0 ? over(art, solid(0, subtract(disc(256, outer), disc(256, outer - 7 * bar)))) : art;
}
static Mask crop(const Mask& m) {
    int x0 = m.w, y0 = m.h, x1 = 0, y1 = 0;
    for (int y = 0; y < m.h; y++) for (int x = 0; x < m.w; x++) if (m.at(x, y)) { x0 = std::min(x0, x); x1 = std::max(x1, x + 1); y0 = std::min(y0, y); y1 = std::max(y1, y + 1); }
    Mask o(std::max(1, x1 - x0), std::max(1, y1 - y0)); for (int y = 0; y < o.h; y++) for (int x = 0; x < o.w; x++) o.at(x, y) = m.at(x + x0, y + y0);
    return o;
}
static Mask pixel_number(int number) {
    static const char* const P[] = {"75557", "26227", "71747", "71717", "55711", "74717", "74757", "71111", "75757", "75717"};
    std::string t = std::to_string(number); const int s = 40; Mask m((4 * int(t.size()) - 1) * s, 5 * s);
    for (int y = 0; y < m.h; y++) for (int x = 0; x < m.w; x++) { int c = x / s; if (c % 4 < 3 && (P[t[c / 4] - '0'][y / s] - '0') & (4 >> c % 4)) m.at(x, y) = 255; }
    return crop(m);
}
static Image number_texture(int number, double size, int font, double bar, uint32_t colour, uint32_t outline) {
    double width = 3 * bar, room = 126 - 2 * width; Mask alpha; // the outline has to fit in the 128 pixels too
    if (font == 0 && size == 1) alpha = shape("Default" + std::to_string(number));
    else {
        Mask s = font == 6 ? pixel_number(number) : crop(shape(NUMBER_FONTS[font] + std::to_string(number)));
        double factor = std::min(42 * size / s.h, room / s.w), side = 128 / factor, left = (s.w - side) / 2, top = (s.h - side) / 2;
        int pad = int(std::ceil(std::max({0.0, -left, -top}))) + 1, w = s.w + 2 * pad, h = s.h + 2 * pad; std::vector<float> f(size_t(w) * h);
        for (int y = 0; y < s.h; y++) for (int x = 0; x < s.w; x++) f[size_t(y + pad) * w + x + pad] = s.at(x, y);
        f = resample(f, w, h, 1, left + pad, top + pad, side, side, 128, 128); alpha = Mask(128, 128);
        for (size_t i = 0; i < f.size(); i++) alpha.p[i] = to_byte(f[i]);
    }
    return over(solid(outline, grow(alpha, width)), solid(colour, alpha));
}
typedef std::vector<std::pair<double, double>> Shape;
static std::vector<Shape> arrows(const std::string& style) { // on the 256x32 wire texture, which repeats along the wire
    auto chevron = [](double x, double l, double t) { return Shape{{x, 5}, {x + t, 5}, {x + l, 16}, {x + t, 27}, {x, 27}, {x + l - t, 16}}; };
    auto triangle = [](double x, double l) { return Shape{{x, 5}, {x + l, 16}, {x, 27}}; };
    std::vector<Shape> o;
    if (style == "Triangle") o = {triangle(108, 40)};
    if (style == "Many triangles") for (int x = 0; x < 256; x += 64) o.push_back(triangle(x + 20, 26));
    if (style == "Chevron") o = {chevron(110, 34, 13)};
    if (style == "Double chevron") o = {chevron(100, 30, 11), chevron(124, 30, 11)};
    if (style == "Many chevrons") for (int x = 0; x < 256; x += 64) o.push_back(chevron(x + 18, 26, 10));
    if (style == "Long arrow") o = {{{60, 13}, {150, 13}, {150, 5}, {192, 16}, {150, 27}, {150, 19}, {60, 19}}};
    if (style == "Fishbone") for (int x = 0; x < 256; x += 32) o.push_back(chevron(x + 6, 20, 6));
    return o;
}
static Image wire_texture(int style, double bar) {
    Image s = picture(style == 1 ? "wire_alternative" : "wire");
    if (style > 1) {
        Image n = s; auto shapes = arrows(WIRE_STYLES[style]); const uint8_t* fill = n.at(0, n.h / 2);
        for (int y = 0; y < s.h; y++) for (int x = 0; x < s.w; x++) {
            int in = 0;
            for (int k = 0; k < 16; k++) { double px = x + (k % 4 + .5) / 4, py = y + (k / 4 + .5) / 4; bool any = false;
                for (auto& g : shapes) { bool c = false; for (size_t i = 0, j = g.size() - 1; i < g.size(); j = i++) if ((g[i].second > py) != (g[j].second > py) && px < (g[j].first - g[i].first) * (py - g[i].second) / (g[j].second - g[i].second) + g[i].first) c = !c; any |= c; }
                in += any; }
            uint8_t* d = s.at(x, y); for (int c = 0; c < 4; c++) d[c] = c < 3 ? to_byte(fill[c] * (16 - in) / 16.0) : fill[3];
            if (y < 2 || y >= s.h - 2) std::copy_n(n.at(x, y < 2 ? y : y - (s.h - 2)), 4, d);
        }
    }
    if (bar == 1) return s;
    Image o = s; double rows = 2 * bar; const uint8_t* edge = s.at(0, 0);
    for (int i = 0; i < std::max(2, int(std::ceil(rows))); i++) { double cover = std::clamp(rows - i, 0.0, 1.0);
        const int ys[2] = {i, s.h - 1 - i}, inside[2] = {std::max(i, 2), std::min(s.h - 1 - i, s.h - 3)};
        for (int e = 0; e < 2; e++) for (int x = 0; x < s.w; x++) for (int c = 0; c < 4; c++) o.at(x, ys[e])[c] = to_byte(s.at(x, inside[e])[c] * (1 - cover) + edge[c] * cover); }
    return o;
}

static const std::string TEX = "$GAME_DATA/Textures/ConnectTool/";
// The texture for a game file, or an empty image to keep the game's own.
static Image make_texture(const std::string& path, const Settings& s) {
    if (path == "$GAME_DATA/Textures/transparent.tga") return s.unconnected ? bearing_texture("transparent", s.bearing_bar / 100, s.bearing_depth / 100, false) : Image();
    if (path.compare(0, TEX.size(), TEX)) return {};
    std::string n = path.substr(TEX.size()); n = n.substr(0, n.find('.'));
    if (n == "cw" || n == "ccw" || n == "controlled" || n == "controlled_ccw") return bearing_texture(n, s.bearing_bar / 100, s.bearing_depth / 100, s.colourblind);
    if (n == "connection") return wire_texture(s.wire_style, s.wire_bar / 100);
    if (n == "motorpoint") return dot_texture(s.dot_percent / 100, s.dot_bar / 100);
    if (n.compare(0, 5, "t_cp_") == 0) return icon_texture(n, s.icon_size / 100, s.dot_bar / 100);
    if (n.compare(0, 2, "j_") == 0) { int i = std::atoi(n.c_str() + 2); return number_texture(i, s.number_size / 100, s.number_font, s.number_bar / 100, s.number_colours ? s.each[i - 1] : s.number_colour, s.outline_colour); }
    return {};
}
static Image half(const Image& s) { // the next smaller copy, which the game uses in the distance
    Image o(std::max(1, s.w / 2), std::max(1, s.h / 2));
    for (int y = 0; y < o.h; y++) for (int x = 0; x < o.w; x++) {
        int a = 0, c[3] = {};
        for (int k = 0; k < 4; k++) { const uint8_t* q = s.at(std::min(s.w - 1, x * 2 + k % 2), std::min(s.h - 1, y * 2 + k / 2)); a += q[3]; for (int i = 0; i < 3; i++) c[i] += q[i] * q[3]; }
        uint8_t* d = o.at(x, y); if (a) for (int i = 0; i < 3; i++) d[i] = uint8_t((c[i] + a / 2) / a); d[3] = uint8_t((a + 2) / 4);
    }
    return o;
}
