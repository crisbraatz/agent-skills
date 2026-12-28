# Check contrast and visual accessibility

For opaque sRGB, normalize channels to 0–1. Linearize c as c/12.92 up to 0.04045, otherwise ((c+0.055)/1.055)^2.4. Compute L = 0.2126R + 0.7152G + 0.0722B. Divide lighter L + 0.05 by darker L + 0.05. Compare before rounding. For transparency or imagery first evaluate actual composite surfaces.

For WCAG 2.2 AA, target 4.5:1 for ordinary text and 3:1 for large text and required non-text UI details where applicable. Logotype text has an exemption. Still inspect its legibility at actual size. Avoid communicating status through color alone. Include labels or meaningful alternatives for informative imagery and respect reduced motion.
