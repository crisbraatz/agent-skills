# Specify color roles and tokens

Start with intended surfaces. Assign background, foreground, accent, text-on-accent and wordmark per theme. Separate invariant artwork colors from interface colors. Record exact sRGB values, roles and allowed pairs. A warm off-white must retain its exact value wherever assigned. Transparent artwork has no baked-in surface.

Resolve each role for one theme at a time. If CSS or JSON is requested, generate both from the same mapping. Compare those values against guides and actual fills. Keep token labels stable when values change and document exceptions such as an invariant multicolor symbol.
