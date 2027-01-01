/**
 * Reroute AI Design Tokens
 * Warm neutral canvas, deep navy ink, ocean teal primary controls, restrained elevation.
 */
export const designTokens = {
  colors: {
    navy: "#102A43",
    navyMuted: "#243B53",
    teal: "#087F8C",
    tealHover: "#066670",
    tealSoft: "#E6F4F5",
    emerald: "#10B981",
    emeraldSoft: "#ECFDF5",
    background: "#F8FAF9",
    surface: "#FFFFFF",
    surfaceMuted: "#F1F5F4",
    border: "#E2E8F0",
    textPrimary: "#102A43",
    textSecondary: "#64748B",
    warning: "#F59E0B",
    warningSoft: "#FFFBEB",
    danger: "#EF4444",
    dangerSoft: "#FEF2F2",
  },
  typography: {
    headingFont: "var(--font-manrope), sans-serif",
    bodyFont: "var(--font-inter), sans-serif",
  },
  radii: {
    sm: "0.5rem",
    md: "0.75rem",
    lg: "1rem",
    xl: "1.25rem",
  },
  motion: {
    fast: 0.15,
    normal: 0.25,
    slow: 0.4,
    ease: [0.22, 1, 0.36, 1] as const,
  },
} as const;
