// Product drawings until there are photos: one flat shape per product type, in the variant's color.
// These colors are the products' own (catalog content), not screen colors: the screen palette is theme.ts.
import type { CSSProperties, JSX } from "react";

export const PRODUCT_COLOR: Record<string, string> = {
  navy: "#2B3A5C",
  black: "#23262B",
  olive: "#5D6B3A",
  red: "#A33A3A",
  sand: "#C9B48F",
};
// Backdrop of the drawing: light enough for the darkest product (black) to stand out on the dark theme.
const BACKDROP: Record<string, string> = {
  navy: "#3A4352",
  black: "#4A5260",
  olive: "#3A4236",
  red: "#43363A",
  sand: "#33363C",
};
const SEAM = "#00000066";
const LIGHT = "#E6EAF0";

type Shape = (fill: string) => JSX.Element;

const coat = (fill: string, quilted = false, hood = false) => (
  <>
    <path d="M42 18h36l8 10 18 10-6 52H86v12H34V90H22l-6-52 18-10z" fill={fill} />
    <path d="M60 22v80" stroke={SEAM} strokeWidth="2" />
    {hood && <path d="M46 18c2 10 26 10 28 0" stroke={SEAM} strokeWidth="3" fill="none" />}
    {quilted && <path d="M30 42h60M28 58h64M30 74h60" stroke={SEAM} strokeWidth="2" />}
    {!quilted && <path d="M38 58h12M70 58h12" stroke={SEAM} strokeWidth="3" />}
  </>
);

const SHAPES: Record<string, Shape> = {
  "rain-jacket": (fill) => coat(fill, false, true),
  parka: (fill) => coat(fill, false, true),
  "wool-coat": (fill) => coat(fill),
  puffer: (fill) => coat(fill, true),
  runner: (fill) => (
    <>
      <path d="M14 72c0-10 6-20 14-24l18-8 10 8 14 4c10 2 28 8 36 14 6 4 6 12 0 14H20c-4 0-6-4-6-8z" fill={fill} />
      <path d="M14 80h92" stroke={LIGHT} strokeWidth="6" strokeLinecap="round" />
      <path d="M44 50l6 10M52 46l6 10M60 48l4 8" stroke={LIGHT} strokeWidth="2" />
    </>
  ),
  sneaker: (fill) => (
    <>
      <path d="M16 74c0-12 8-20 18-22l16-4 14 8c12 4 30 8 38 14 4 3 4 10 0 10H20c-3 0-4-3-4-6z" fill={fill} />
      <path d="M16 80h88" stroke={LIGHT} strokeWidth="8" strokeLinecap="round" />
    </>
  ),
  boot: (fill) => (
    <>
      <path d="M34 20h30v44l26 8c8 2 14 8 14 14v6H30z" fill={fill} />
      <path d="M28 94h78" stroke="#111" strokeWidth="7" strokeLinecap="round" />
      <path d="M40 34h18M40 44h18M40 54h18" stroke={SEAM} strokeWidth="2" />
    </>
  ),
  sweater: (fill) => (
    <>
      <path d="M40 22h40l24 14-6 50-12-4v20H34V82l-12 4-6-50z" fill={fill} />
      <path d="M34 96h52M22 80l12 2M98 80l-12 2" stroke={SEAM} strokeWidth="4" />
    </>
  ),
  shirt: (fill) => (
    <>
      <path d="M40 20h40l24 14-8 18-12-6v56H36V46l-12 6-8-18z" fill={fill} />
      <path d="M60 24v78M50 20l10 12 10-12" stroke={SEAM} strokeWidth="2" fill="none" />
    </>
  ),
  tee: (fill) => (
    <>
      <path d="M40 22h40l26 14-8 18-12-6v54H34V48l-12 6-8-18z" fill={fill} />
      <path d="M48 22c2 8 22 8 24 0" stroke={SEAM} strokeWidth="3" fill="none" />
    </>
  ),
  trousers: (fill) => (
    <>
      <path d="M36 16h48l6 90H68L60 46l-8 60H30z" fill={fill} />
      <path d="M36 24h48" stroke={SEAM} strokeWidth="3" />
    </>
  ),
  jeans: (fill) => (
    <>
      <path d="M36 16h48l6 90H68L60 46l-8 60H30z" fill={fill} />
      <path d="M36 24h48M44 30c4 6 10 6 12 0M64 30c2 6 8 6 12 0" stroke={SEAM} strokeWidth="2" fill="none" />
    </>
  ),
  shorts: (fill) => (
    <>
      <path d="M32 30h56l6 50H68l-8-26-8 26H26z" fill={fill} />
      <path d="M32 38h56M34 56h12M74 56h12" stroke={SEAM} strokeWidth="3" />
    </>
  ),
  beanie: (fill) => (
    <>
      <path d="M26 78c0-30 16-46 34-46s34 16 34 46z" fill={fill} />
      <rect x="22" y="74" width="76" height="18" rx="5" fill={fill} />
      <path d="M22 80h76" stroke={SEAM} strokeWidth="2" />
      <circle cx="60" cy="28" r="8" fill={fill} />
    </>
  ),
  belt: (fill) => (
    <>
      <path d="M10 52h100v16H10z" fill={fill} />
      <rect x="44" y="46" width="24" height="28" rx="3" fill="none" stroke="#C9CDD4" strokeWidth="4" />
    </>
  ),
  tote: (fill) => (
    <>
      <path d="M26 42h68l-6 62H32z" fill={fill} />
      <path d="M42 42c0-28 36-28 36 0" stroke={fill} strokeWidth="6" fill="none" />
    </>
  ),
};

export function ProductArt({ image, color, className }: { image: string; color: string; className?: string }) {
  const shape = SHAPES[image] ?? SHAPES.tee;
  return (
    <div className={className ? `art ${className}` : "art"} style={{ "--backdrop": BACKDROP[color] ?? BACKDROP.black } as CSSProperties}>
      <svg viewBox="0 0 120 120" aria-hidden="true">
        {shape(PRODUCT_COLOR[color] ?? PRODUCT_COLOR.black)}
      </svg>
    </div>
  );
}

export const knownImages = Object.keys(SHAPES);
