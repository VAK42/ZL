type TagThemeRole = "primary" | "success" | "warning" | "destructive" | "muted";
type Rgb = { r: number; g: number; b: number };
const tagThemeClasses: Record<TagThemeRole, { chip: string; dot: string }> = {
  primary: {
    chip: "bg-primary-soft border-primary text-primary-soft-foreground",
    dot: "bg-primary",
  },
  success: {
    chip: "bg-success-soft border-success text-success-soft-foreground",
    dot: "bg-success",
  },
  warning: {
    chip: "bg-warning-soft border-warning text-warning-soft-foreground",
    dot: "bg-warning",
  },
  destructive: {
    chip: "bg-destructive-soft border-destructive text-destructive-soft-foreground",
    dot: "bg-destructive",
  },
  muted: {
    chip: "bg-muted border-border text-muted-foreground",
    dot: "bg-muted-foreground",
  },
};
function parseTagColor(value: string): Rgb | undefined {
  const color = value.trim().toLowerCase();
  if (!color || color === "transparent") return undefined;
  if (color.startsWith("#")) {
    const hex = color.slice(1);
    if (![3, 4, 6, 8].includes(hex.length) || !/^[\da-f]+$/.test(hex)) return undefined;
    const expanded = hex.length <= 4 ? [...hex].map((digit) => digit + digit).join("") : hex;
    if (expanded.length === 8 && Number.parseInt(expanded.slice(6), 16) === 0) return undefined;
    return {
      r: Number.parseInt(expanded.slice(0, 2), 16),
      g: Number.parseInt(expanded.slice(2, 4), 16),
      b: Number.parseInt(expanded.slice(4, 6), 16),
    };
  }
  const match = color.match(/^rgba?\((.*)\)$/);
  if (!match) return undefined;
  const parts = match[1].replace(/\s*\/\s*/, " ").split(/[\s,]+/).filter(Boolean);
  if (parts.length < 3) return undefined;
  const channels = parts.slice(0, 3).map((part) => {
    const number = Number.parseFloat(part);
    return part.endsWith("%") ? (number * 255) / 100 : number;
  });
  const alpha = parts[3] ? Number.parseFloat(parts[3]) : 1;
  if (channels.some((channel) => !Number.isFinite(channel)) || !Number.isFinite(alpha) || alpha <= 0) {
    return undefined;
  }
  return {
    r: Math.max(0, Math.min(255, channels[0])),
    g: Math.max(0, Math.min(255, channels[1])),
    b: Math.max(0, Math.min(255, channels[2])),
  };
}
function getHue({ r, g, b }: Rgb): { hue: number; saturation: number } {
  const red = r / 255;
  const green = g / 255;
  const blue = b / 255;
  const max = Math.max(red, green, blue);
  const min = Math.min(red, green, blue);
  const delta = max - min;
  let hue = 0;
  if (delta > 0) {
    if (max === red) hue = 60 * (((green - blue) / delta) % 6);
    else if (max === green) hue = 60 * ((blue - red) / delta + 2);
    else hue = 60 * ((red - green) / delta + 4);
  }
  return { hue: (hue + 360) % 360, saturation: max === 0 ? 0 : delta / max };
}
export function getZaloTagTheme(color: string | undefined): { chip: string; dot: string } {
  const rgb = color ? parseTagColor(color) : undefined;
  if (!rgb) return tagThemeClasses.primary;
  const { hue, saturation } = getHue(rgb);
  if (saturation < 0.16) return tagThemeClasses.muted;
  if (hue < 15 || hue >= 335) return tagThemeClasses.destructive;
  if (hue < 65) return tagThemeClasses.warning;
  if (hue < 170) return tagThemeClasses.success;
  if (hue < 315) return tagThemeClasses.primary;
  return tagThemeClasses.destructive;
}