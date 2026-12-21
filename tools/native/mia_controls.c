#include <stddef.h>
#include <stdint.h>

#ifdef _WIN32
#define MIA_EXPORT __declspec(dllexport)
#else
#define MIA_EXPORT __attribute__((visibility("default")))
#endif

enum MiaProperty {
    MIA_GAIN = 0,
    MIA_PAN = 1,
    MIA_CUTOFF = 2,
    MIA_DISTANCE = 3
};

typedef struct {
    const double *points;
    size_t count;
    uint32_t property;
} MiaCurve;

typedef struct {
    double gain;
    double pan;
    double attack;
    double release;
    double duration;
    size_t count;
    MiaCurve curves[4];
} MiaControls;

MIA_EXPORT uint32_t mia_controls_abi(void) {
    return 1;
}

static double clamp(double value, double low, double high) {
    if (value < low) return low;
    if (value > high) return high;
    return value;
}

/* Points are validated and strictly increasing before they reach this function. */
static double interpolate(const MiaCurve *curve, double x) {
    const double *points = curve->points;
    const size_t count = curve->count;
    if (x <= points[0]) return points[1];

    size_t low = 1, high = count;
    while (low < high) {
        size_t middle = low + (high - low) / 2;
        if (points[2 * middle] < x) low = middle + 1;
        else high = middle;
    }
    if (low == count) return points[2 * (count - 1) + 1];
    const double *a = points + 2 * (low - 1);
    const double *b = points + 2 * low;
    double t = (x - a[0]) / (b[0] - a[0]);
    return a[1] + (b[1] - a[1]) * t;
}

/* Evaluate all curves and the envelope in one native call. */
MIA_EXPORT void mia_controls_evaluate(const MiaControls *controls,
                                      const double *values, double age,
                                      double *result) {
    double gain = controls->gain;
    double pan = controls->pan;
    double cutoff = 20000.0;
    double distance = 0.0;

    for (size_t i = 0; i < controls->count; ++i) {
        const MiaCurve *curve = &controls->curves[i];
        double value = interpolate(curve, values[i]);
        switch (curve->property) {
        case MIA_GAIN: gain *= value; break;
        case MIA_PAN: pan = value; break;
        case MIA_CUTOFF: cutoff = value; break;
        case MIA_DISTANCE: distance = value; break;
        }
    }

    if (controls->attack)
        gain *= clamp(age / controls->attack, 0.0, 1.0);
    if (controls->release)
        gain *= clamp((controls->duration - age) / controls->release, 0.0, 1.0);
    gain /= 1.0 + 0.22 * distance;
    result[0] = clamp(gain, 0.0, 1.0);
    result[1] = pan;
    result[2] = clamp(cutoff, 80.0, 20000.0);
}
